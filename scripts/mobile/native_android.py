"""Build native app with worktree-local SDK/JDK, never install or start servers."""
from pathlib import Path
import runpy, subprocess, sys, os
ROOT = Path(__file__).resolve().parents[2]
tools = runpy.run_path(str(ROOT/'scripts/mobile/android_local.py'))
env = tools['environment']()
if os.environ.get('CONFIA_NATIVE_API_BASE_URL'):
    env['CONFIA_NATIVE_API_BASE_URL'] = os.environ['CONFIA_NATIVE_API_BASE_URL']
key = ROOT/'runtime/mobile-teacher/android/native-debug.keystore'
if not key.exists():
    subprocess.run([str(tools['JDK']/'bin/keytool'), '-genkeypair', '-keystore', str(key),
        '-storepass', 'android', '-alias', 'androiddebugkey', '-keypass', 'android',
        '-keyalg', 'RSA', '-keysize', '2048', '-validity', '10000',
        '-dname', 'CN=ConfIA Native Debug,O=Local Development,C=BR'], env=env, check=True)
    key.chmod(0o600)
tasks = sys.argv[1:] or ['testDebugUnitTest', 'assembleDebug']
raise SystemExit(subprocess.call([str(ROOT/'mobile/teacher-native/gradlew'), '--no-daemon', '--max-workers=2', *tasks], cwd=ROOT/'mobile/teacher-native', env=env))
