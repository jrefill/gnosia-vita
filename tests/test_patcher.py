"""python -m unittest discover tests   (about ten seconds; nothing is downloaded from the internet)"""
import base64, hashlib, http.server, io, json, os, re, shutil, ssl, struct, subprocess, sys, tarfile, tempfile, threading, time, unittest, urllib.error, urllib.request, zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vita_patcher import Cancelled, PatcherError, build, saves, toolchain

BODY = os.urandom(3_000_000)


class Server(http.server.BaseHTTPRequestHandler):
    seen = []
    def do_GET(self):
        Server.seen.append(self.headers.get('Range')); at, end, asked = 0, len(BODY), self.headers.get('Range') if self.path != '/norange' else None
        if asked: a, b = asked[6:].split('-'); at = int(a); end = int(b) + 1 if b else end
        if at >= len(BODY): self.send_response(416); self.end_headers(); return
        body = BODY if self.path != '/bad' else b'x' * len(BODY)
        self.send_response(206 if asked else 200); self.send_header('Content-Length', str(end - at)); self.end_headers()
        try: self.wfile.write(body[at:end])
        except OSError: pass  # the patcher had enough
    def log_message(self, *a): pass


def quiet(*a): pass


class Downloads(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Server); threading.Thread(target=cls.server.serve_forever, daemon=True).start()
    @classmethod
    def tearDownClass(cls): cls.server.shutdown(); cls.server.server_close()
    def setUp(self):
        Server.seen.clear(); self.tmp = tempfile.TemporaryDirectory(); self.dir = Path(self.tmp.name); self.addCleanup(self.tmp.cleanup)
    def item(self, path='/file', **k):
        return dict(name='x', url=f'http://127.0.0.1:{self.server.server_port}{path}', size=len(BODY), sha256=hashlib.sha256(BODY).hexdigest()) | k

    def test_whole_then_kept(self):
        for _ in range(2): self.assertEqual(toolchain.download(self.item(), self.dir, quiet).read_bytes(), BODY)
        self.assertEqual(len(Server.seen), 1)
    def test_goes_on(self):
        (self.dir/'file.part').write_bytes(BODY[:1000]); self.assertEqual(toolchain.download(self.item(), self.dir, quiet).read_bytes(), BODY); self.assertEqual(Server.seen, ['bytes=1000-'])
    def test_server_without_ranges(self):
        (self.dir/'norange.part').write_bytes(b'junk'); self.assertEqual(toolchain.download(self.item('/norange'), self.dir, quiet).read_bytes(), BODY)
    def test_whole_part(self):
        (self.dir/'file.part').write_bytes(BODY); self.assertEqual(toolchain.download(self.item(), self.dir, quiet).read_bytes(), BODY)
    def test_damaged_part_starts_again(self):
        (self.dir/'file.part').write_bytes(b'junk'); self.assertEqual(toolchain.download(self.item(), self.dir, quiet).read_bytes(), BODY); self.assertEqual(Server.seen, ['bytes=4-', None])
    def test_wrong_file_refused(self):
        with self.assertRaisesRegex(PatcherError, 'hash'): toolchain.download(self.item('/bad'), self.dir, quiet)
        self.assertEqual(list(self.dir.iterdir()), [])
    def test_only_the_start(self):
        n = 1_000_000; want = dict(size=n, start=True, sha256=hashlib.sha256(BODY[:n]).hexdigest()); get = lambda path='/file': toolchain.download(self.item(path, **want), self.dir, quiet).read_bytes()
        self.assertEqual(get(), BODY[:n]); get(); self.assertEqual(Server.seen, [f'bytes=0-{n - 1}']); self.assertEqual(get('/norange'), BODY[:n])
        (self.dir/'file').unlink(); (self.dir/'file.part').write_bytes(BODY[:1000]); self.assertEqual(get(), BODY[:n]); self.assertEqual(Server.seen[-1], f'bytes=1000-{n - 1}')
        (self.dir/'file').write_bytes(BODY); self.assertEqual(get(), BODY); self.assertEqual(len(Server.seen), 3)  # the whole file, saved by hand, is right too
        (self.dir/'file').write_bytes(BODY[:n - 1]); self.assertEqual(get(), BODY[:n])
        with self.assertRaisesRegex(PatcherError, 'hash'): get('/bad')
    def test_sha512(self):
        i = self.item(sha512=hashlib.sha512(BODY).hexdigest(), size=0); del i['sha256']; self.assertEqual(toolchain.download(i, self.dir, quiet).read_bytes(), BODY)
    def test_offline(self):
        with self.assertRaisesRegex(PatcherError, 'Try again'): toolchain.download(self.item() | {'url': 'http://127.0.0.1:9/file'}, self.dir, quiet)
    def refuse_certificate(self, error):
        real, modes = urllib.request.urlopen, []
        def urlopen(request, timeout, context):
            modes.append(context.verify_mode)
            if context.verify_mode == ssl.CERT_REQUIRED: raise urllib.error.URLError(error)
            return real(request, timeout=timeout, context=context)
        patch = mock.patch.object(urllib.request, 'urlopen', urlopen); patch.start(); self.addCleanup(patch.stop); return modes
    def test_bad_certificate_goes_by_hash(self):
        modes = self.refuse_certificate(ssl.SSLCertVerificationError('certificate has expired'))
        self.assertEqual(toolchain.download(self.item(), self.dir, quiet).read_bytes(), BODY); self.assertEqual(modes, [ssl.CERT_REQUIRED, ssl.CERT_NONE])
    def test_bad_certificate_wrong_file_refused(self):
        self.refuse_certificate(ssl.SSLCertVerificationError('certificate has expired'))
        with self.assertRaisesRegex(PatcherError, 'hash'): toolchain.download(self.item('/bad'), self.dir, quiet)
        self.assertEqual(list(self.dir.iterdir()), [])
    def test_other_ssl_errors_keep_the_check(self):
        modes = self.refuse_certificate(ssl.SSLError('handshake failure'))
        with self.assertRaisesRegex(PatcherError, 'Try again'): toolchain.download(self.item(), self.dir, quiet)
        self.assertEqual(modes, [ssl.CERT_REQUIRED])
    def test_cancel_keeps_part(self):
        def stop(*a): raise Cancelled('Cancelled')
        with self.assertRaises(Cancelled): toolchain.download(self.item(), self.dir, stop)
        self.assertTrue((self.dir/'file.part').stat().st_size)


class Unpacking(unittest.TestCase):
    def setUp(self): self.tmp = tempfile.TemporaryDirectory(); self.dir = Path(self.tmp.name); self.addCleanup(self.tmp.cleanup)
    def tar(self, name, *members):
        path = self.dir/name
        with tarfile.open(path, 'w:gz') as t:
            for n, data in members: i = tarfile.TarInfo(n); i.size = len(data); t.addfile(i, io.BytesIO(data))
        return path
    def test_tar(self):
        item = dict(name='x', url='http://h/a.tar.gz', to='tool', strip=1); a = self.tar('a.tar.gz', ('top/bin/x', b'1'), ('top/y', b'2'))
        (self.dir/'tool').mkdir(); (self.dir/'tool/old').write_text('old'); toolchain.unpack(a, item, self.dir, quiet)
        self.assertEqual((self.dir/'tool/bin/x').read_bytes(), b'1'); self.assertFalse((self.dir/'tool/old').exists()); self.assertFalse((self.dir/'tool.new').exists())
    def test_zip(self):
        item = dict(name='x', url='http://h/a.zip', to='tool', strip=1); a = self.dir/'a.zip'
        with zipfile.ZipFile(a, 'w') as z: z.writestr('top/', ''); z.writestr('top/bin/ffmpeg.exe', b'1'); z.writestr('top/LICENSE.txt', b'2')
        toolchain.unpack(a, item, self.dir, quiet)
        self.assertEqual((self.dir/'tool/bin/ffmpeg.exe').read_bytes(), b'1'); self.assertEqual((self.dir/'tool/LICENSE.txt').read_bytes(), b'2')
        self.assertFalse((self.dir/'tool/top').exists())
    def test_only_some_of_a_wheel(self):
        a = self.dir/'z.whl'
        with zipfile.ZipFile(a, 'w') as z:
            for n in ('z/zig', 'z/lib/include/a.h', 'z/lib/libc/b.h', 'z-1.dist-info/METADATA'): i = zipfile.ZipInfo(n); i.external_attr = (0o755 if n == 'z/zig' else 0o644) << 16; z.writestr(i, n)
        toolchain.unpack(a, {'name': 'z', 'url': 'x/z.whl', 'to': 'z', 'strip': 1, 'only': ('zig', 'lib/include/')}, self.dir, quiet)
        self.assertEqual({p.relative_to(self.dir/'z').as_posix() for p in (self.dir/'z').rglob('*') if p.is_file()} - {'.patcher-file'}, {'zig', 'lib/include/a.h'}); self.assertEqual((self.dir/'z/zig').read_text(), 'z/zig')
        if os.name != 'nt': self.assertTrue(os.access(self.dir/'z/zig', os.X_OK)); self.assertFalse(os.access(self.dir/'z/lib/include/a.h', os.X_OK))
    def test_tar_cannot_leave(self):
        item = dict(name='x', url='http://h/a.tar.gz', to='tool', strip=0)
        with self.assertRaises(tarfile.FilterError): toolchain.unpack(self.tar('a.tar.gz', ('../../out', b'1')), item, self.dir, quiet)
        self.assertFalse((self.dir.parent/'out').exists())
    def test_kit_update(self):
        def kit(files):
            p = self.dir/'kit.zip'
            with zipfile.ZipFile(p, 'w') as z:
                for n, b in files.items(): z.writestr(n, b)
                z.writestr('licenses.txt', 'l'); z.writestr('kit.json', json.dumps({'files': {n: hashlib.sha256(b).hexdigest() for n, b in files.items()}}))
            return p
        work = self.dir/'w'; work.mkdir()
        with mock.patch.object(toolchain, 'kit_file', lambda: kit({'port/a': b'1', 'port/b': b'2'})): toolchain.unpack_kit(work, quiet)
        os.utime(work/'port/a', (1000, 1000))
        with mock.patch.object(toolchain, 'kit_file', lambda: kit({'port/a': b'1', 'port/c': b'3'})): toolchain.unpack_kit(work, quiet)
        self.assertEqual((work/'port/a').stat().st_mtime, 1000); self.assertEqual(sorted(p.name for p in (work/'port').iterdir()), ['a', 'c'])


class Build(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.dir = Path(self.tmp.name).resolve(); self.addCleanup(self.tmp.cleanup); d = self.dir/'GNOSIA/Gnosia_Data'
        for n in ('globalgamemanagers', 'level0', 'sharedassets0.assets', 'Managed/Assembly-CSharp.dll', 'Managed/Unity.TextMeshPro.dll', 'StreamingAssets/aa/settings.json'): (d/n).parent.mkdir(parents=True, exist_ok=True); (d/n).touch()
        self.game = build.Game(d.parent)
    def run_(self, out, work, **k): return build.build_vpk(self.game, out, work, progress=quiet, log=quiet, **k)
    def test_game(self):
        self.assertEqual(build.Game(self.game.data).root, self.game.root)
        with self.assertRaises(PatcherError): build.Game(self.dir)
        (self.game.data/'level0').unlink()
        with self.assertRaisesRegex(PatcherError, 'incomplete'): build.Game(self.game.root)
    def test_defaults_leave_the_game_alone(self):
        here = os.getcwd(); os.chdir(self.game.data)
        try: self.assertEqual(build.default_output(self.game), self.dir/'gnosia.vpk'); self.assertFalse(self.game.holds(build.default_work(self.game)))
        finally: os.chdir(here)
    def test_refusals(self):
        with self.assertRaisesRegex(PatcherError, 'game'): self.run_(self.game.root/'a.vpk', self.dir/'w')
        self.assertTrue(build.work_problem(Path('/a b/c'))); self.assertTrue(build.work_problem(Path('/josé/c'))); self.assertTrue(build.work_problem(self.game.root/'w', self.game)); self.assertFalse(build.work_problem(Path('/a/c')))
        (self.dir/'mine').mkdir(); (self.dir/'mine/photo.jpg').write_text('x'); (self.dir/'mine/kit.json').write_text('{"files": {"port/patch.py": ""}}')
        with mock.patch.object(build, 'work_problem', lambda *a: ''), self.assertRaisesRegex(PatcherError, 'not empty'): self.run_(self.dir/'a.vpk', self.dir/'mine')
        self.assertTrue((self.dir/'mine/photo.jpg').exists())
        (self.dir/'out/gnosia_vita').mkdir(parents=True); (self.dir/'out/gnosia_vita/photo.jpg').write_text('x')
        with self.assertRaisesRegex(PatcherError, 'data folder'): self.run_(self.dir/'out/a.vpk', self.dir/'w2', kind=build.SPLIT)
        with self.assertRaisesRegex(PatcherError, 'data folder'): self.run_(self.dir/'out', self.dir/'w2', kind=build.DATA)
        self.assertTrue(build.data_folder_problem(self.game.root, self.game)); self.assertTrue(build.data_folder_problem(self.dir, self.game))
        self.assertFalse(build.data_folder_problem(self.dir/'elsewhere/gnosia_vita', self.game))
    def test_kinds(self):
        """What each kind of package asks port/patch.py for, and where its things go."""
        out = self.dir/'out'; out.mkdir(); asked = []
        def fake(command, *a):
            asked.append(command); at = lambda k: Path(command[command.index(k) + 1]) if k in command else None
            if at('--out'): at('--out').write_bytes(b'vpk')
            if at('--data-folder'): at('--data-folder').mkdir(exist_ok=True); (at('--data-folder')/'radical-first-use.txt').touch()
        with mock.patch.object(build, '_run', fake), mock.patch.object(build, 'work_problem', lambda *a: ''), \
             mock.patch.object(toolchain, 'prepare', lambda *a: None), mock.patch.object(build, 'free_gb', lambda *a: 99.):
            r = {k: self.run_(out if k == build.DATA else out/'a', self.dir/f'w-{k}', kind=k) for k in (build.ONE, build.SPLIT, build.DATA)}
            s = self.run_(out/'a', self.dir/'w-s', saves=self.dir/'none')  # no saves in there: the package counts all the same
        self.assertEqual((s['vpk_bytes'], s['saves']), (3, '')); self.assertIn('no usable', s['saves_problem']); self.assertEqual(r[build.ONE]['saves_problem'], '')
        asked.pop()
        self.assertEqual([('--out' in c, '--data-folder' in c) for c in asked], [(True, False), (True, True), (False, True)])
        self.assertEqual([(r[k]['vpk'], r[k]['data_folder'], r[k]['vpk_bytes']) for k in r], [(str(out/'a.vpk'), '', 3), (str(out/'a.vpk'), str(out/'gnosia_vita'), 3), ('', str(out/'gnosia_vita'), 0)])
        self.assertEqual(build.saves_folder(out), build.saves_folder(out/'a.vpk'))
        self.assertEqual([p.name for p in self.dir.iterdir() if p.name.startswith('w-')], [])
    def test_lines(self):
        seen, logged = [], []; code = "print('@step 2 5 Doing it');print('@progress 3 9');print('hello')"
        build._run([sys.executable, '-u', '-c', code], lambda *a: seen.append(a), logged.append, lambda: False)
        self.assertEqual(seen, [('Step 2 of 5: Doing it', 0, 0), ('Step 2 of 5: Doing it', 3, 9)]); self.assertEqual(logged, ['hello'])
        with self.assertRaisesRegex(PatcherError, '^no\nmore$'): build._run([sys.executable, '-c', "print('@error no');print('more');raise SystemExit(1)"], quiet, quiet, lambda: False)
    def test_cancel_ends_the_children_too(self):
        mark = self.dir/'mark'; child = f"import time\nwhile True: open({str(mark)!r},'a').write('x'); time.sleep(.05)"
        code = f"import subprocess,sys,time; subprocess.Popen([sys.executable,'-c',{child!r}]); time.sleep(60)"; t = time.time()
        with self.assertRaises(Cancelled): build._run([sys.executable, '-c', code], quiet, quiet, lambda: mark.exists())
        self.assertLess(time.time() - t, 20); size = mark.stat().st_size; time.sleep(.5); self.assertEqual(mark.stat().st_size, size)


class Saves(unittest.TestCase):
    """Two made-up files in the game's own format, encrypted with OpenSSL: a slot, and options that list slots 1 and 3."""
    SLOT = base64.b64decode('eDvw9AeD1nRHCuXaO3xrPXlJksLcCrm37A6q6+AUXQY0MBNFO4mc/IhBTrFwP0MmSLG2IO5WKbQFpDQ/5xXTrMT+nMSM8e1PjuzZdiziVEJ09GfQvxcqLKCRggSPl3uH9BqMDh0IOk6L4Kz+e/NcYAI87CjSmjylzVZZU9IT5LXsGzgF2hk0nz2n/5hhiHd+2KlxzwRg1BuVcGNDFFFutJlZJ77QOeeIGUes3jIHXI3R5EO/C1e5Cd6xp/Jhps2z')
    OPTIONS = base64.b64decode('5z1tWD+UtCSN+Ft+qizt1DKgwLWK23ISySqiEzoDFoZ0cLPhXvLb7p86D/82Rw4zkm7A3TszNT4+e6zhw02klg==')
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.dir = Path(self.tmp.name).resolve(); self.addCleanup(self.tmp.cleanup); self.pc = self.dir/'pc/save'; self.out = self.dir/'gnosia_saves'
        for n in ('slot0/auto', 'slot0/0100', 'slot0/past/0104', 'slot2/auto', 'slot2/0100'): (self.pc/n).parent.mkdir(parents=True, exist_ok=True); (self.pc/f'{n}.data').write_bytes(self.SLOT)
        (self.pc/'setting').mkdir(); (self.pc/'setting/setting.data').write_bytes(self.OPTIONS); (self.pc/'setting/keyboardconfig.xml').write_text('<x/>')
    def there(self): return sorted(p.relative_to(self.out/'save').as_posix() for p in (self.out/'save').rglob('*') if p.is_file())
    def convert(self): return saves.convert(self.pc, self.out, quiet)
    def test_aes(self):  # the example of FIPS 197
        self.assertEqual(saves._aes_cbc(bytes.fromhex('69c4e0d86a7b0430d8cdb78070b4c55a'), bytes(range(16)), bytes(16)).hex(), '00112233445566778899aabbccddeeff')
    def test_copies_all_but_the_keys(self):
        before = {p: p.read_bytes() for p in self.pc.rglob('*') if p.is_file()}; self.assertTrue(self.convert()); self.assertTrue(self.convert())  # again: ours to replace
        self.assertEqual(self.there(), ['setting/setting.data', 'slot0/0100.data', 'slot0/auto.data', 'slot0/past/0104.data', 'slot2/0100.data', 'slot2/auto.data'])
        self.assertEqual((self.out/'save/slot0/auto.data').read_bytes(), self.SLOT); self.assertIn(saves.VITA, (self.out/saves.NOTE).read_text('utf-8'))
        self.assertEqual(before, {p: p.read_bytes() for p in self.pc.rglob('*') if p.is_file()}); self.assertEqual(saves.read(self.pc)[1], ['Slot 1: Test, loop 3, day 2', 'Slot 3: Test, loop 3, day 2'])
    def test_damaged(self):
        (self.pc/'slot0/past/0104.data').write_bytes(self.SLOT[:-16]); self.assertFalse(self.convert()); self.assertNotIn('slot0/past/0104.data', self.there()); self.assertIn('setting/setting.data', self.there())
        for bad in (b'', b'x', bytes(32), self.SLOT[:64] + bytes(16) + self.SLOT[80:], self.SLOT + bytes(16)):
            (self.pc/'slot2/auto.data').write_bytes(bad); self.assertFalse(self.convert()); self.assertEqual(self.there(), ['slot0/0100.data', 'slot0/auto.data'])  # without a list that names slot 3
        (self.pc/'slot0/0100.data').write_bytes(b'x')
        with self.assertRaisesRegex(PatcherError, 'no usable'): self.convert()
        self.assertEqual(self.there(), ['slot0/0100.data', 'slot0/auto.data'])  # the last good ones are still there
    def test_refusals(self):
        for out in (self.pc, self.pc/'a', self.dir/'pc'):
            with self.assertRaisesRegex(PatcherError, 'in or around'): saves.convert(self.pc, out, quiet)
        self.out.mkdir(); (self.out/'photo.jpg').write_text('x')
        with self.assertRaisesRegex(PatcherError, 'made by'): self.convert()
        with self.assertRaisesRegex(PatcherError, 'No Gnosia saves'): saves.pick(self.dir)
        self.assertEqual(saves.pick(self.dir/'pc'), self.pc)
    def test_found(self):
        home = self.dir/'home'; there = home/saves.WINDOWS
        with mock.patch.dict(os.environ, USERPROFILE=str(home)): self.assertIsNone(saves.find()); shutil.copytree(self.pc, there); self.assertEqual(saves.find(), there)


class Engine(unittest.TestCase):
    """The ready-made engine (port/ready.py)."""
    NINJA = """build build.ninja: RERUN_CMAKE | C$:/w/CMakeLists.txt

build CMakeFiles/radical_runtime.dir/a.cpp.obj: CXX_COMPILER__radical_runtime_unscanned_Release C$:/w/references/a.cpp || order
  DEFINES = -DA
  FLAGS = -O3{plain}
  INCLUDES = -IC$:/w/references

build CMakeFiles/radical_audio.dir/b.c.obj: C_COMPILER__radical_audio_unscanned_Release C$:/w/references/b.c
  FLAGS = -O3

build libradical_audio.a: C_STATIC_LIBRARY_LINKER__radical_audio_Release CMakeFiles/radical_audio.dir/b.c.obj

build CMakeFiles/radical_game_code.dir/g.cpp.obj: CXX_COMPILER__radical_game_code_unscanned_Release C$:/w/g.cpp
  FLAGS = -O2

build radical_vita_game: CXX_EXECUTABLE_LINKER__radical_vita_game_Release CMakeFiles/radical_runtime.dir/a.cpp.obj | libradical_audio.a
"""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.dir = Path(self.tmp.name); self.addCleanup(self.tmp.cleanup)
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'port')); import ready as engine; self.engine = engine
        self.build, self.ready, self.sdk = (self.dir/n for n in ('build', 'ready', 'sdk')); self.files = {'references/radical/a.cpp': '1', 'port/x.py': '2'}
        for d in (self.build, self.ready, self.sdk): d.mkdir()
        (self.sdk/'version_info.txt').write_text('Built at now\nnewlib 1\n'); self.ninja('')
        _, need, options = engine.plan(self.build/'build.ninja', {Path('C:/w'): '@'}); self.need = need
        for n in need: (self.ready/n).parent.mkdir(parents=True, exist_ok=True); (self.ready/n).write_bytes(n.encode())
        (self.ready/'engine.json').write_text(json.dumps({'format': engine.FORMAT, 'sources': engine.sources(self.files), 'compiler': engine.compiler(self.sdk), 'options': options,
                                                          'files': {n: hashlib.sha256(n.encode()).hexdigest() for n in need}}))
    def ninja(self, plain): (self.build/'build.ninja').write_text(self.NINJA.replace('{plain}', plain))
    def use(self, files=None): return self.engine.use(self.ready, self.build, files or self.files, self.sdk, {Path('C:/w'): '@'})
    def test_takes_the_engine_steps_out(self):
        self.assertEqual(self.need, ['CMakeFiles/radical_runtime.dir/a.cpp.obj', 'libradical_audio.a']); self.assertEqual(self.use({**self.files, 'port/x.py': 'new'}), '')
        text = (self.build/'build.ninja').read_text(); self.assertEqual([l.split(':')[0] for l in text.splitlines() if l.startswith('build ')], ['build build.ninja', 'build CMakeFiles/radical_game_code.dir/g.cpp.obj', 'build radical_vita_game'])
        self.assertEqual((self.build/'libradical_audio.a').read_bytes(), b'libradical_audio.a')
    def test_the_kits_own_paths_do_not_matter(self): self.ninja(' -ffile-prefix-map=C$:/w=.'); self.assertEqual(self.use(), '')
    def test_compiles_when_anything_differs(self):
        before = (self.build/'build.ninja').read_bytes(); self.assertIn('sources', self.use({'references/radical/a.cpp': 'new'})); self.assertEqual((self.build/'build.ninja').read_bytes(), before)
        self.ninja(' -DB'); self.assertIn('options', self.use()); self.ninja('')
        (self.ready/'libradical_audio.a').write_bytes(b'x'); self.assertIn('damaged', self.use()); self.assertEqual((self.build/'build.ninja').read_bytes(), before)
        (self.sdk/'version_info.txt').write_text('newlib 2\n'); self.assertIn('compiler', self.use()); shutil.rmtree(self.ready); self.assertIn('none', self.use())
    def test_jobs(self):
        for memory, cpus, jobs in ((7.31, 12, 6), (3.9, 4, 1), (15.9, 12, 11), (2, 2, 1)):
            with mock.patch.object(build, 'memory_gb', lambda: memory), mock.patch.object(os, 'cpu_count', lambda: cpus): self.assertEqual(build.default_jobs(), jobs)


class Package(unittest.TestCase):
    """port/patch.py's last step, on a made-up build: the three kinds of package."""
    def setUp(self):
        import importlib.util
        self.tmp = tempfile.TemporaryDirectory(); d = self.dir = Path(self.tmp.name).resolve(); self.addCleanup(self.tmp.cleanup)
        spec = importlib.util.spec_from_file_location('patch_under_test', Path(__file__).resolve().parents[1]/'port/patch.py')
        p = self.p = importlib.util.module_from_spec(spec); spec.loader.exec_module(p)
        p.BUILD, p.W, p.R, p.DATA, p.TROPHIES = d/'build', d/'work', d/'kit', d/'data', d/'TROPHY.TRP'; p.progress = lambda *a: None; self.mk('kit/licenses.txt').write_text('l')
        for n in ('icon0.png', 'bg0.png', 'template.xml'): self.mk(f'kit/port/livearea/{n}').write_bytes(b'new ' + n.encode())
        with zipfile.ZipFile(self.mk('build/radical_vita_game.vpk'), 'w') as z:
            z.writestr('eboot.bin', b'SCE\0rest'); z.writestr('radical-game.txt', p.settings(False))
            for n in ('sce_sys/icon0.png', 'sce_sys/param.sfo', 'cg/cg-programs.txt', f'typetrees/{p.UNITY}.bin'): z.writestr(n, b'x')
        for n in p.DATA_FILES: self.mk(f'data/{n}').write_bytes(n.encode())
        for n in p.GAME_FILES: self.mk(f'work/{n}').write_bytes(b'x')
        for n in ('engine.bin', 'game.suprx'): self.mk(f'build/{n}').write_bytes(b'SCE\0' + n.encode())
        self.mk('build/engine.sfo').write_bytes(b'sfo')
    def mk(self, name): path = self.dir/name; path.parent.mkdir(parents=True, exist_ok=True); return path
    def package(self, card, vpk=True):
        import argparse
        a = argparse.Namespace(out=self.dir/'out/gnosia.vpk' if vpk else None, data_folder=self.dir/'out/gnosia_vita' if card else None); (self.dir/'out').mkdir(exist_ok=True); self.p.package(a)
        if not vpk: return None
        with zipfile.ZipFile(a.out) as z: return {n: z.read(n) for n in z.namelist()}
    def test_one_file(self):
        z = self.package(False)
        for n in self.p.DATA_FILES: self.assertEqual(z[f'data/{n}'], n.encode())
        self.assertEqual((z['sce_sys/icon0.png'], z['sce_sys/livearea/contents/bg0.png']), (b'new icon0.png', b'new bg0.png'))
        self.assertIn(b'data app0:/data\n', z['radical-game.txt']); self.assertEqual([p.name for p in (self.dir/'out').iterdir()], ['gnosia.vpk'])
    def folder(self):
        f = self.dir/'out/gnosia_vita'
        for n in self.p.DATA_FILES: self.assertEqual((f/n).read_bytes(), n.encode())
        for n in self.p.GAME_FILES: self.assertTrue((f/n).is_file())
        self.assertEqual((f/'game.suprx').read_bytes(), b'SCE\0game.suprx')
    def test_with_folder(self):
        """The VPK holds the engine alone: it is what others may be given."""
        for _ in range(2):  # the second build replaces the first
            z = self.package(True); self.assertEqual(z['eboot.bin'], b'SCE\0engine.bin'); self.folder(); said = z['radical-game.txt'].decode(); self.assertNotIn('app0:', said)
            self.assertEqual(set(z), {'eboot.bin', 'radical-game.txt', 'licenses.txt', 'sce_sys/param.sfo', 'sce_sys/icon0.png', 'sce_sys/livearea/contents/bg0.png', 'sce_sys/livearea/contents/template.xml'})
            for l in ('data ux0:data/gnosia_vita', 'cg_programs ux0:data/gnosia_vita/cg/cg-programs.txt', 'schemas ux0:data/gnosia_vita/typetrees'): self.assertIn(l + '\n', said)
        self.assertEqual(sorted(p.name for p in (self.dir/'out').iterdir()), ['gnosia.vpk', 'gnosia_vita'])
        with zipfile.ZipFile(self.dir/'out/gnosia.vpk', 'a') as z: z.writestr('cg/a.cg', 'x')
        with self.assertRaisesRegex(self.p.Failed, 'cg/a.cg'): self.p.check(self.dir/'out/gnosia.vpk', {}, True)
    def test_data_only(self):
        for n in ('radical_vita_game.vpk', 'engine.bin', 'engine.sfo'): (self.dir/'build'/n).unlink()  # not made then
        for _ in range(2): self.package(True, vpk=False); self.folder()
        self.assertEqual([p.name for p in (self.dir/'out').iterdir()], ['gnosia_vita']); (self.dir/'build/game.suprx').write_bytes(b'')
        with self.assertRaises(self.p.Failed): self.package(True, vpk=False)
        self.folder()  # a failed build leaves the earlier one
    def test_trophies(self):
        name = 'sce_sys/trophy/GNSA00001_00/TROPHY.TRP'; self.assertNotIn(name, self.package(False))
        self.p.TROPHIES.write_bytes(b'pack'); self.assertEqual(self.package(False)[name], b'pack')
    def test_incomplete(self):
        (self.dir/'data/level0').unlink()
        with self.assertRaisesRegex(self.p.Failed, 'level0'): self.package(False)
        self.assertEqual(list((self.dir/'out').iterdir()), [])


class Trophies(unittest.TestCase):
    """port/trophies.py: Steam's list, made up here, and the pack."""
    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('trophies_under_test', Path(__file__).resolve().parents[1]/'port/trophies.py')
        self.t = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.t)
    def list(self, names=None, languages=('english', 'japanese')):
        s = lambda v: v.encode() + b'\0'; text = lambda k, v: b'\1' + s(k) + s(v); table = lambda k, *v: b'\0' + s(k) + b''.join(v) + b'\x08'
        bits = [table(str(i), text('name', n), b'\2' + s('bit') + bytes(4), table('display', *(table(k, *(text(l, f'{k} {i} {l}') for l in languages)) for k in ('name', 'desc')), text('hidden', str(int(i in (14, 15, 16))))))
                for i, n in enumerate(names or self.t.IDS)]
        return table('1608290', table('stats', table('1', text('type', 'ACHIEVEMENTS'), table('bits', *bits)))) + b'\x08'
    def test_list(self):
        known = self.t.read_list(self.list()); self.assertEqual(len(known), 26); self.assertEqual([n for n, k in enumerate(self.t.IDS, 1) if known[k][0]], [15, 16, 17])
        rows = self.t.rows(known, *self.t.LANGUAGES[1][::2]); self.assertEqual((rows[1]['name'], rows[26]['detail'], rows[0]['ttype']), ('name 0 japanese', 'desc 25 japanese', 'P'))
        self.assertEqual(self.t.rows(known, *self.t.LANGUAGES[2][::2])[1]['name'], 'name 0 english')  # a language the list lacks
        self.assertEqual(sum({'P': 0, 'G': 90, 'S': 30}[r['ttype']] for r in rows), 1020)
    def test_other_lists(self):
        for raw in (b'', b'\0', self.list()[:300], self.list(self.t.IDS[:-1]), self.list(['X', *self.t.IDS[1:]]), self.list(languages=('japanese',))):
            with self.assertRaises(ValueError): self.t.read_list(raw)
    def test_numbers(self):  # the game's own, which the console keeps progress by
        self.assertEqual([self.t.IDS.index('ACHI_' + n) + 1 for n in ('GINA', 'KUKUL', 'GNOSIA_0', 'ALLSKILL', 'BUGPLAY')], [1, 14, 15, 20, 26])


class Split(unittest.TestCase):
    """port/vita/split.py: the two halves of the program agree on what they give each other."""
    def setUp(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'port/vita')); import split; self.s = split
    def test_lists(self):
        l = self.s.lists()
        for names in l.values(): self.assertEqual(names, sorted(set(names)))
        self.assertFalse(set(l['imports']) & set(l['exports'])); self.assertIn(self.s.THREAD, l['exports']); self.assertIn('GC_set_abort_func', l['exports']); self.assertIn('malloc', l['imports'])
    def test_tables(self):
        self.assertEqual(self.s._table(['b', 'a'], 't').split('t:\n')[-1].split(), ['.word', 'b', '.word', 'a'])
        s = self.s._stubs(['b', 'a'], 't'); self.assertLess(s.index('b:\n movw ip,#:lower16:(t+0)'), s.index('a:\n movw ip,#:lower16:(t+4)')); self.assertIn('t: .space 8\n', s); self.assertIn('t_count: .word 2\n', s)
    def test_abi_changes_with_the_headers_only(self):
        with tempfile.TemporaryDirectory() as d:
            h = Path(d)/'runtime/a.h'; h.parent.mkdir(); h.write_bytes(b'int a;\n'); one = self.s.abi(Path(d)); (h.parent/'a.cpp').write_text('x'); self.assertEqual(self.s.abi(Path(d)), one)
            h.write_bytes(b'int a;\r\n'); self.assertEqual(self.s.abi(Path(d)), one); h.write_bytes(b'long a;\n'); self.assertNotEqual(self.s.abi(Path(d)), one)


if __name__ == '__main__': unittest.main()
