import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
from readpaper import reservoir as r, llm_cache as lc, push
import pipeline

class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data = self.root / 'data'
        self.days = self.data / 'days'
        self.days.mkdir(parents=True)
        self.patches = []
        for module, attrs in [(r, dict(ROOT=self.root, DATA=self.data, DAYS=self.days,
            SEEN=self.data/'seen.json', POOL=self.data/'pool.json', POLICY=self.root/'policy.json')),
            (lc, dict(CACHE=self.root/'cache', DATA=self.data)),
            (pipeline, dict(ROOT=self.root, DATA=self.data)),
            (push, dict(DATA=self.data, DAYS=self.days, TRANSLATIONS=self.data/'translations.json'))]:
            for key, value in attrs.items():
                p = patch.object(module, key, value); p.start(); self.patches.append(p)
        self.cfg = dict(directions=[dict(key='agent_security', enabled=True, queries=['agent'], keywords='agent'),
                                    dict(key='watermark', enabled=True, queries=['watermark'], keywords='watermark')],
                        candidates_per_query=50, abs_fetch_limit=0)
        for module in (r, pipeline):
            p = patch.object(module, 'load_topics', return_value=self.cfg); p.start(); self.patches.append(p)

    def tearDown(self):
        for p in reversed(self.patches): p.stop()
        self.tmp.cleanup()

    def papers(self, count):
        out=[]
        for i in range(count):
            aid=f'2611.{i:05d}'
            pdf=self.root/'papers'/f'{aid}.pdf'
            pdf.parent.mkdir(exist_ok=True); pdf.write_bytes(b'%PDF-test')
            out.append(dict(id=aid, arxiv_id=aid, title=f'Paper {i}', pdf_local=f'papers/{aid}.pdf',
                            topics=['agent_security' if i%2 else 'watermark'], score=i))
        r.write(r.POOL, {'records': out})
        return out

    def test_version_dedup_against_delivered(self):
        papers=self.papers(6)
        r.write(r.SEEN, [papers[0]['id']+'v2'])
        self.assertEqual(len(r.available()),5)
        copy=dict(papers[1],id='2611.99999',arxiv_id='2611.99999')
        r.write(r.POOL,{'records':papers+[copy]})
        self.assertEqual(len(r.available()),5)

    def test_full_stock_replenish_has_no_network(self):
        self.papers(50)
        with patch.object(pipeline,'cmd_fetch',side_effect=AssertionError('network')):
            pipeline.cmd_replenish(SimpleNamespace(force=False))

    def test_daily_push_full_stock_has_no_search_or_download(self):
        papers=self.papers(30)
        for p in papers:
            p.update(abstract_zh='摘要',intro_zh='引言',guide={k:'内容' for k in push.GUIDE_KEYS})
        r.write(r.POOL, {'records':papers})
        calls=[]
        def run(args, **kw):
            calls.append(args)
            if 'finalize' in args:
                ids=args[args.index('--ids')+1].split(',')
                r.write(self.days/'2026-12-07.json',[p for p in papers if p['id'] in ids])
        with patch.object(push,'_run_script',side_effect=run), patch.object(push,'day_ready',return_value=True):
            push._attempt('2026-12-07')
        self.assertFalse(any('fetch' in a or 'replenish' in a for a in calls))

    def test_partial_day_preserved_and_not_duplicated(self):
        papers=self.papers(8)
        r.write(self.days/'2026-12-07.json',papers[:2])
        chosen=push._select_ids('2026-12-07')
        self.assertEqual(chosen[:2],[p['id'] for p in papers[:2]])
        self.assertEqual(len(set(chosen)),5)

    def test_query_watermark_skips_successful_queries(self):
        stamp=r.now().isoformat()
        r.write(self.data/'retrieval_state.json',{'queries':{'agent':{'at':stamp,'through':'2026-12-06'}}})
        client=unittest.mock.Mock()
        client.search.return_value=[]
        with patch.object(pipeline,'ArxivClient',return_value=client):
            pipeline.cmd_fetch(SimpleNamespace(days=None,force=False))
        self.assertEqual(client.search.call_count,1)
        self.assertEqual(client.search.call_args.args[0],'watermark')

    def test_stage_checkpoint_translation_survives_guide_failure(self):
        row=dict(id='2611.00001',title='paper',abstract='abs',intro='intro')
        r.write(self.days/'2026-12-07.json',[row])
        with patch.object(push,'_translate_record',return_value=dict(title_zh='标题',abstract_zh='摘要',intro_zh='引言')) as tr, \
             patch.object(push,'_guide_record',side_effect=[RuntimeError('guide failed'),{k:'内容' for k in push.GUIDE_KEYS}]):
            with self.assertRaises(RuntimeError): push._enrich('2026-12-07')
            push._enrich('2026-12-07')
            self.assertEqual(tr.call_count,1)

    def test_llm_content_cache_and_budget(self):
        cfg={'api':dict(model='test',base_url='http://local',protocol='openai',temperature=.2)}
        call=unittest.mock.Mock(return_value='ok')
        messages=[dict(role='user',content='same')]
        for _ in range(2): self.assertEqual(lc.invoke(messages,cfg,10,'auto:guide',call),'ok')
        self.assertEqual(call.call_count,1)
        r.write(r.POLICY,{'auto_llm_calls_per_day':1})
        with self.assertRaisesRegex(RuntimeError,'budget'):
            lc.invoke([dict(role='user',content='different')],cfg,10,'auto:guide',call)
        self.assertEqual(lc.invoke(messages,cfg,10,'interactive',call),'ok')
        self.assertEqual(call.call_count,2)

    def test_llm_failed_request_not_retried_immediately(self):
        cfg={'api':dict(model='test')}
        call=unittest.mock.Mock(side_effect=RuntimeError('provider failure'))
        with self.assertRaises(RuntimeError): lc.invoke([],cfg,10,'auto:guide',call)
        with self.assertRaisesRegex(RuntimeError,'cooldown'): lc.invoke([],cfg,10,'auto:guide',call)
        self.assertEqual(call.call_count,1)

    def test_finalize_existing_day_does_not_redownload(self):
        p=dict(id='2611.00001',title='old',pdf_local='papers/old.pdf',abstract_zh='a',intro_zh='i')
        r.write(self.days/'2026-12-07.json',[p])
        with patch.object(pipeline,'prepare_record',side_effect=AssertionError('download')):
            pipeline.cmd_finalize(SimpleNamespace(date='2026-12-07',ids=p['id']))
        self.assertEqual(r.read(self.days/'2026-12-07.json',[])[0]['pdf_local'],'papers/old.pdf')

if __name__=='__main__': unittest.main()
