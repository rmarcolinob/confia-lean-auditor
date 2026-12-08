// No installers, license acceptance, global Java changes or shared Gradle cache.
import {existsSync, mkdirSync, readFileSync, writeFileSync, chmodSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '../..');
const sdk = process.env.ANDROID_HOME || process.env.ANDROID_SDK_ROOT;
const javaHome = process.env.JAVA_HOME;
const missing = [];
if (!javaHome || !existsSync(path.join(javaHome, 'bin/javac'))) missing.push('Explicit JAVA_HOME pointing to JDK 21');
else {
  const version = spawnSync(path.join(javaHome, 'bin/javac'), ['-version'], {encoding:'utf8'});
  if (version.status !== 0 || !/^javac 21\./.test(version.stdout + version.stderr)) missing.push('JDK 21 is required by Capacitor 8.6.3');
}
if (!sdk) missing.push('Explicit ANDROID_HOME for an authorized SDK installation');
for (const part of ['platforms/android-36/android.jar', 'build-tools/35.0.0/aapt2', 'licenses/android-sdk-license']) {
  if (!sdk || !existsSync(path.join(sdk, part))) missing.push('SDK: ' + part);
}
if (missing.length) {
  console.error('BLOCKED before Gradle: tools/licenses not available. Nothing installed.\n' + missing.map(x => '- '+x).join('\n'));
  process.exit(2);
}
function run(command, args, extra = {}) {
  const result = spawnSync(command, args, {cwd:here, stdio:'inherit', ...extra});
  if (result.status !== 0) process.exit(result.status || 1);
}
run(process.execPath, ['build.mjs']);
run(process.execPath, ['node_modules/@capacitor/cli/bin/capacitor', 'sync', 'android']);
const local = path.join(root, 'runtime/mobile-teacher/android'); mkdirSync(local, {recursive:true});
// Android's conventional debug certificate only; never a distribution key.
const debugKey = path.join(local, 'debug.keystore');
if (!existsSync(debugKey)) {
  run(path.join(javaHome, 'bin/keytool'), ['-genkeypair', '-noprompt', '-keystore', debugKey,
    '-storepass', 'android', '-keypass', 'android', '-alias', 'androiddebugkey',
    '-dname', 'CN=Android Debug,O=Android,C=US', '-keyalg', 'RSA', '-keysize', '2048', '-validity', '10000']);
  chmodSync(debugKey, 0o600);
}

run('./gradlew', ['--no-daemon', '--max-workers=2', '--no-parallel', '--console=plain', ':app:assembleDebug'], {
  cwd:path.join(here, 'android'),
  env:{...process.env, GRADLE_USER_HOME:path.join(local, 'gradle'), ANDROID_USER_HOME:path.join(local, 'user'), ANDROID_HOME:sdk, JAVA_HOME:javaHome}
});
const apk = path.join(here, 'android/app/build/outputs/apk/debug/app-debug.apk');
const checksum = createHash('sha256').update(readFileSync(apk)).digest('hex');
writeFileSync(apk+'.sha256', checksum+'  app-debug.apk\n');
console.log('DEBUG APK: '+apk+'\nSHA-256: '+checksum+'\nExperimental native transport is opt-in; Android runtime/Keystore validation is still required.');
