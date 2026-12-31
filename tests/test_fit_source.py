import json
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase, skipUnless

from tools.fit_source import SourceBatch, firmware_issue


def messages(serial=17293845, version=19.18, product=3992):
    base = dict(product=product, manufacturer=1, serial_number=serial)
    return [SimpleNamespace(name='file_id',type=4,**base),
            SimpleNamespace(name='device_info',device_index=0, software_version=version,**base)]


class SourceTests(TestCase):
    def test_identity_and_privacy(self):
        source = messages()
        sensor = messages(18910995,3.8,4024)[1]
        sensor.device_index = 1
        row = SourceBatch().add([*source,sensor,source[1]],[(11111000,22222000)])
        self.assertEqual(row,dict(product_ids=[3992],creator_messages=2,
                                  software_versions=[19.18],has_serial=True,issues=[]))
        for value in ['17293845','18910995','11111000','22222000']:
            self.assertNotIn(value,json.dumps(row))

    def test_counter_does_not_qualify_as_normal_recording(self):
        for label in ('fr255_fixes','fr255_total','other_sensor'):
            desc = SimpleNamespace(name='field_description',field_name=label)
            result = SourceBatch().add([*messages(),desc],[(0,20)])
            self.assertEqual(bool(result['issues']),label!='other_sensor')
            self.assertNotIn(label,json.dumps(result))

    def test_product(self):
        for product in [3990,3991,3993,4024,None]:
            for msg in (0,1):
                source = messages()
                source[msg].product = product
                with self.subTest(product=product,msg=msg):
                    self.assertIn('FR255',SourceBatch().add(source,[(0,10)])['issues'][0])
        for field,value in [('manufacturer',255),('type',6)]:
            source = messages()
            setattr(source[0],field,value)
            self.assertTrue(SourceBatch().add(source,[(0,10)])['issues'])

    def test_missing_and_conflicting(self):
        base = messages()
        for source in [[],base[:1],base[1:],base+base[:1],messages(None),messages(0),
                       messages(0xffffffff),messages(version=None),messages(version=0),
                       base+messages(98712345)[1:],base+messages(version=19.19)[1:]]:
            self.assertTrue(SourceBatch().add(source,[(0,10)])['issues'])
        base[0].serial_number = None
        self.assertFalse(SourceBatch().add(base,[(0,10)])['issues'])

    def test_across_activities(self):
        batch = SourceBatch()
        self.assertFalse(batch.add(messages(),[(0,10)])['issues'])
        self.assertFalse(batch.add(messages(),[(10,20)])['issues'])
        issues = batch.add(messages(11223344,19.2),[(20,30)])['issues']
        self.assertEqual(len(issues),2)
        self.assertNotIn('11223344',str(issues))
        self.assertFalse(batch.add(messages(),[(30,40)])['issues'])

    def test_order_and_overlap(self):
        batch = SourceBatch()
        batch.add(messages(),[(30,40),(70,80)])
        # 即使第二份 FIT 完全落在第一份的暂停期间也需要复核。
        self.assertIn('重叠',batch.add(messages(),[(50,60)])['issues'][0])
        issues = batch.add(messages(),[(5,30)])['issues']
        self.assertEqual(len(issues),1)
        self.assertIn('顺序',issues[0])
        self.assertIn('重叠',batch.add(messages(),[(30,80)])['issues'][0])

    def test_firmware(self):
        for label in ('19.10','v19.1',' V19.10 '):
            self.assertIsNone(firmware_issue(label,[19.1]))
        for label in ('19.01','19.11','bat','19.100','19'):
            self.assertTrue(firmware_issue(label,[19.1]))
        self.assertIsNone(firmware_issue('19.00',[19.]))

    @skipUnless(find_spec('fit_tool') and find_spec('garmin_fit_sdk'),'需要两套 FIT 依赖')
    def test_sdk_roundtrip(self):
        from garmin_fit_sdk import Encoder, Profile
        from tools.activity_fit import read_activity
        from tools.fit_crosscheck import check
        # 对照有相同时间和轨迹但不同设备元数据的两份文件。
        batch = SourceBatch()
        with TemporaryDirectory() as folder:
            for product in (3992,3990):
                encoder = Encoder()
                def send(kind, **fields):
                    encoder.on_mesg(Profile['mesg_num'][kind],fields)
                t = 1104624000
                device = dict(manufacturer=1,product=product,serial_number=17293845)
                send('FILE_ID',type='activity',time_created=t,**device)
                send('DEVICE_INFO',timestamp=t,device_index=0,software_version=19.18,**device)
                send('EVENT',timestamp=t,event=0,event_type=0)
                send('RECORD',timestamp=t,position_lat=0,position_long=0)
                send('EVENT',timestamp=t+30,event=0,event_type=4)
                send('LAP',timestamp=t+30,start_time=t,message_index=0,lap_trigger=7,
                     total_elapsed_time=30,total_timer_time=30,total_distance=30)
                send('SESSION',timestamp=t+30,start_time=t,total_timer_time=30,total_elapsed_time=30)
                send('ACTIVITY',timestamp=t+30,num_sessions=1,total_timer_time=30)
                path = Path(folder)/f'{product}.fit'
                path.write_bytes(encoder.close())
                self.assertTrue(check(path)['timing_agrees'])
                _,ms,_,windows = read_activity(path)
                row = batch.add(ms,windows)
                if product==3992:
                    self.assertEqual(row['issues'],[])
                    self.assertEqual(row['software_versions'],[19.18])
                else:
                    self.assertIn('FR255',row['issues'][0])
                    self.assertIn('重叠',row['issues'][1])

    def test_simulator_sources(self):
        folder = Path(__file__).resolve().parents[1]/'docs/measurements'
        archive = json.loads((folder/'fit-source.json').read_text())
        runs = json.loads((folder/'pause-trials.json').read_text())
        runs.update(json.loads((folder/'pause-recheck.json').read_text())['runs'])
        self.assertEqual(len({r['sha256'] for r in archive}),14)
        for r in archive:
            self.assertEqual(r['sha256'],runs[r['case']][r['field']]['sha256'])
            self.assertEqual(r['product_ids'],[3992])
            self.assertFalse(r['has_serial'])
            self.assertIn('序列号',r['issues'][0])
            self.assertNotIn('serial_number',r)

    def test_dual_decoder_metadata(self):
        from tools.fit_crosscheck import check_source_fields
        source = messages()
        raw = {'file_id_mesgs':[vars(source[0]).copy()],'device_info_mesgs':[vars(source[1]).copy()]}
        check_source_fields(raw,source)
        source[1].serial_number = 17345678
        with self.assertRaisesRegex(ValueError,'serial_number') as captured:
            check_source_fields(raw,source)
        self.assertNotIn('17345678',str(captured.exception))
        self.assertNotIn('17293845',str(captured.exception))

    def test_long_synthetic(self):
        path = Path(__file__).resolve().parents[1]/'docs/measurements/long-fit.json'
        data = json.loads(path.read_text())
        self.assertEqual(data['source'],'synthetic')
        self.assertEqual(data['activity']['timer_s'],36000)
        self.assertEqual(data['matched_actions'],52)
        self.assertFalse(data['source_check']['has_serial'])
        self.assertIn('FR255',' '.join(data['review']))
        self.assertEqual(data['review'],data['source_check']['issues'])
