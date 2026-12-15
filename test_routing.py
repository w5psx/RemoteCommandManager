import unittest
from unittest.mock import Mock, patch
import queue
import threading
import json
import urllib.request
import interactive
import remote_manager as manager
import updater


class Routing(unittest.TestCase):
    def setUp(self):
        self.app = manager.App.__new__(manager.App)
        self.app.events = queue.Queue()
        self.app.stop = threading.Event()

    def run_device(self, name, probe, command='sudo apt update'):
        app = self.app
        app.execute = Mock(side_effect=[0, probe, 0])
        app.worker(dict(name=name, local='localhost', user='test'), 'Automatic', command, False)
        return [call.args[1][-1] for call in app.execute.call_args_list]

    def test_mixed_selection(self):
        self.assertEqual(self.run_device('Pi', 0).count('sudo apt update'), 1)
        self.assertNotIn('sudo apt update',self.run_device('Ubuntu', 1))
        events = [e for e in self.app.events.queue if e[0]=='sudo']
        self.assertEqual(len(events),1)
        _,name,args = events[0]
        self.assertEqual(name,'Ubuntu')
        self.assertEqual(args[-3:],['-tt','test@localhost','sudo apt update'])
        self.assertIn('StrictHostKeyChecking=yes',args)

    def test_batch(self):
        for command in ('hostname','sudo -n true'):
            self.assertEqual(self.run_device('Pi',0,command),['true',command])
        self.assertNotIn('sudo apt update', self.run_device('Ubuntu',255))
        self.assertFalse(any(e[0]=='sudo' for e in self.app.events.queue))

    @unittest.skipUnless(interactive.os.name=='nt','Windows terminal')
    def test_windows_arguments(self):
        args=['ssh','-tt','test@localhost','sudo apt update']
        with patch('winpty.PtyProcess.spawn') as spawn, patch('interactive.threading.Thread'):
            interactive.Session(args)
            spawn.assert_called_once_with(args,dimensions=(24,80))

    @patch.object(interactive.webbrowser,'open',return_value=True)
    def test_new_selection(self,browser):
        console = interactive.Console()
        self.addCleanup(console.close)
        origin = f'http://127.0.0.1:{console.server.server_port}'
        def send(action,name='Pi',page='a'*24):
            data=json.dumps(dict(action=action,name=name,page=page,data='test')).encode()
            req=urllib.request.Request(origin+'/'+console.token+'/',data,
                {'Origin':origin,'Content-Type':'application/json'})
            with urllib.request.urlopen(req,timeout=5) as response:
                return json.load(response)
        console.open({'Pi':['pi'],'Ubuntu':['ubuntu']})
        send('claim')
        self.assertEqual(send('list')['names'],['Pi','Ubuntu'])
        pi=Mock()
        pi.drain.return_value={'data':'','ended':False}
        console.sessions['Pi']=pi
        console.open({'Ubuntu':['ubuntu']})
        with self.assertRaises(urllib.error.HTTPError) as stale:
            send('poll')
        stale.exception.close()
        send('claim')
        self.assertEqual(send('list')['names'],['Ubuntu'])
        self.assertEqual(send('poll'),{})
        for action in ('input','resize','disconnect','connect'):
            with self.assertRaises(urllib.error.HTTPError) as denied:
                send(action)
            denied.exception.close()
        pi.drain.assert_not_called()
        pi.send.assert_not_called()
        pi.close.assert_not_called()
        console.open({'Pi':['pi']})
        send('claim')
        self.assertEqual(send('list')['names'],['Pi'])
        self.assertEqual(list(send('poll')),['Pi'])

    def test_reload(self):
        console = interactive.Console(one_shot=True)
        self.addCleanup(console.close)
        console.profiles['Ubuntu'] = ['test']
        origin = f'http://127.0.0.1:{console.server.server_port}'
        def send(action):
            body = json.dumps(dict(action=action,name='Ubuntu',page='a'*24)).encode()
            req = urllib.request.Request(origin+'/'+console.token+'/',body,
                {'Origin':origin,'Content-Type':'application/json'})
            with urllib.request.urlopen(req, timeout=5) as r:
                return json.load(r)
        with patch.object(interactive,'Session') as session:
            send('claim')
            self.assertTrue(send('list')['once'])
            send('connect')
            session.return_value.ended = True
            send('claim')
            with self.assertRaises(urllib.error.HTTPError) as error:
                send('connect')
            error.exception.close()
            session.assert_called_once()

    def test_startup(self):
        app = self.app
        app.update_status = Mock()
        app.update_checked = False
        release = ('v9.0.0',{}, {})
        for response in (OSError('offline'),None,release):
            with patch.object(updater,'latest',side_effect=[response]), patch.object(
                    updater.threading,'Thread',side_effect=lambda target,daemon:Mock(start=target)):
                updater.startup(app)
            state = 'available' if response==release else 'current' if response is None else 'failed'
            self.assertEqual(app.events.get_nowait(),('update',release if response==release else None,state))
            self.assertTrue(app.events.empty())
        app.update_checked = True
        with patch.object(updater,'check') as check:
            updater.offer(app,release)
            check.assert_not_called()
