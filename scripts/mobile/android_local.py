"""Project-local Android tooling; license prompts must be answered in a terminal."""
from pathlib import Path
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / 'runtime/mobile-teacher/android'
JDK = LOCAL / 'jdk/jdk-21.0.13.1+2/Contents/Home'
SDK = LOCAL / 'sdk'
MANAGER = SDK / 'cmdline-tools/15859902/bin/sdkmanager'

def environment():
    # Do not propagate AI/API credentials or Java/Gradle startup overrides.
    env = {key: value for key, value in os.environ.items() if key in
           {'PATH', 'HOME', 'USER', 'LOGNAME', 'LANG', 'LC_ALL', 'TERM', 'SHELL', 'SYSTEMROOT'}}
    for directory in ['gradle', 'user', 'tmp', 'prefs']:
        (LOCAL / directory).mkdir(parents=True, exist_ok=True)
    env.update(JAVA_HOME=str(JDK), ANDROID_HOME=str(SDK),
               GRADLE_USER_HOME=str(LOCAL / 'gradle'), ANDROID_USER_HOME=str(LOCAL / 'user'),
               ANDROID_EMULATOR_HOME=str(LOCAL / 'user'), TMPDIR=str(LOCAL / 'tmp'),
               JAVA_TOOL_OPTIONS=f'-Djava.util.prefs.userRoot={LOCAL / "prefs"} -Djava.io.tmpdir={LOCAL / "tmp"}',
               CONFIA_MOBILE_API_BASE_URL='http://localhost:8891', CONFIA_MOBILE_NATIVE_SESSION=os.environ.get('CONFIA_MOBILE_NATIVE_SESSION', '0'), CONFIA_MOBILE_BUILD_ENV='development')
    env['PATH'] = str(JDK / 'bin') + os.pathsep + env.get('PATH', '/usr/bin:/bin')
    return env

def main():
    command = sys.argv[1] if len(sys.argv) == 2 else ''
    if command not in {'versions', 'install-sdk', 'build', 'gradle-version'}:
        raise SystemExit('Usage: python3 scripts/mobile/android_local.py {versions|install-sdk|build|gradle-version}')
    if not (JDK / 'bin/javac').is_file() or not MANAGER.is_file():
        raise SystemExit('BLOCKED: project-local JDK / Android command-line tools are missing.')
    env = environment()
    if command == 'install-sdk':
        if not sys.stdin.isatty():
            raise SystemExit('Manual terminal required: read the SDK license and answer yourself; no automatic acceptance.')
        args = [str(MANAGER), f'--sdk_root={SDK}', 'platforms;android-36', 'build-tools;35.0.0']
        print('Only required SDK packages requested. Review license prompts before accepting.', flush=True)
    elif command == 'versions':
        for args in [[str(JDK/'bin/javac'), '-version'], [str(MANAGER), '--version']]:
            result = subprocess.run(args, cwd=ROOT, env=env, check=False)
            if result.returncode: return result.returncode
        return 0
    elif command == 'gradle-version':
        args = [str(ROOT/'mobile/teacher/android/gradlew'), '--no-daemon', '--max-workers=2', '--version']
    else:
        args = ['node', str(ROOT/'mobile/teacher/android-build.mjs')]
    return subprocess.run(args, cwd=ROOT/'mobile/teacher/android' if command == 'gradle-version' else ROOT,
                          env=env, check=False).returncode

if __name__ == '__main__':
    raise SystemExit(main())
