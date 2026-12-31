"""Deterministic tests of Trakanon FTE parsing (no EQ client or network)."""
import datetime as dt
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tempfile
import types
import unittest
import re

SOURCE=Path(__file__).resolve().parents[1]/'HUD'/'event_timers.py'
class TrakanonFTE(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        folder=Path(self.temp.name)
        shutil.copyfile(SOURCE,folder/'event_timers.py')
        # Small catalog fixture; isolates the FTE behavior from the release-only data.
        (folder/'eqtool_timers.json').write_text(json.dumps({'kael':[],'boats':[],'aoes':[
            {'zone':'sebilis','name':'Trakanon Poison Breath','pattern':'Poison Breath','seconds':35},
            {'zone':'kael','name':'Other raid AoE','pattern':'Other blast','seconds':20}]}))
        stub=types.ModuleType('buff_timers')
        stub.STAMP=re.compile(r'^\[((?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) [^]]+)\]\s*(.*)$')
        previous=sys.modules.get('buff_timers')
        sys.modules['buff_timers']=stub
        try:
            spec=importlib.util.spec_from_file_location('fte_test_engine',folder/'event_timers.py')
            mod=importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        finally:
            if previous is None:sys.modules.pop('buff_timers',None)
            else:sys.modules['buff_timers']=previous
        self.t=mod.Timers({'shared_enabled':False})
        self.now=dt.datetime(2026,12,26,1,0,0).timestamp()
    def feed(self,text,offset=0,zone='sebilis',lag=0):
        stamp=dt.datetime.fromtimestamp(self.now+offset).strftime('%a %b %d %H:%M:%S %Y')
        self.t.consume(f'[{stamp}] {text}',self.now+offset+lag,zone)
    def test_guild_fte_and_log_clock(self):
        self.feed('Trakanon engages Tankname of <Example Guild>!',lag=2)
        self.assertEqual(self.t.local['trak:banish']['ends'],self.now+45)
        self.assertEqual(self.t.local['trak:poison']['ends'],self.now+35)
    def test_legacy_and_duplicate(self):
        self.feed('Trakanon engages Tankname!')
        self.feed('Trakanon engages Tankname of <Example Guild>!',offset=1)
        self.assertEqual(self.t.local['trak:banish']['ends'],self.now+45)
    def test_not_damage_chat_or_other_boss(self):
        self.feed('You resist the Poison Breath spell!')
        self.feed("Someone tells the guild, 'Trakanon engages Tankname!'")
        self.feed('Otherdragon engages Tankname of <Example Guild>!')
        self.assertFalse(self.t.local)
        self.feed('Trakanon engages Tankname!')
        self.feed('You resist the Poison Breath spell!',offset=10)
        self.assertEqual(self.t.local['trak:poison']['ends'],self.now+35)
    def test_death_and_new_engage(self):
        self.feed('Trakanon engages Tankname!')
        self.feed('You have slain Trakanon!',offset=4)
        self.assertFalse(self.t.local)
        self.feed('Trakanon engages Othername of <Example Guild>!',offset=5)
        self.assertEqual(self.t.local['trak:banish']['ends'],self.now+50)
    def test_zone_exit_and_other_aoe(self):
        self.feed('Trakanon engages Tankname!')
        self.feed('Other blast',offset=10,zone='kael')
        self.assertNotIn('trak:poison',self.t.local)
        self.assertIn('aoe:kael:Other raid AoE',self.t.local)
    def test_stale_or_disabled(self):
        self.feed('Trakanon engages Tankname!',lag=30)
        self.assertFalse(self.t.local)
        self.t.configure({'raid':False})
        self.feed('Trakanon engages Tankname!')
        self.assertFalse(self.t.local)
if __name__=='__main__':unittest.main()
