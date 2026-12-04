import crypto from 'node:crypto';
import fs from 'node:fs/promises';
const app = '6767889535';
const key = Buffer.from(process.env.APP_STORE_CONNECT_API_KEY_BASE64 ?? '', 'base64').toString();
if (!key.includes('PRIVATE KEY')) throw new Error('Existing Apple API credential is required');
function jwt() {
  const now = Math.floor(Date.now() / 1000);
  const data = [{alg:'ES256',kid:process.env.APP_STORE_CONNECT_API_KEY_ID,typ:'JWT'},
    {iss:process.env.APP_STORE_CONNECT_API_ISSUER_ID,iat:now,exp:now+1200,aud:'appstoreconnect-v1'}]
    .map(value => Buffer.from(JSON.stringify(value)).toString('base64url')).join('.');
  return data + '.' + crypto.sign('sha256',Buffer.from(data),{key,dsaEncoding:'ieee-p1363'}).toString('base64url');
}
async function get(path) {
  const parsed = new URL(path, 'https://api.appstoreconnect.apple.com');
  const appBuilds = parsed.pathname === '/v1/builds' && parsed.searchParams.get('filter[app]') === app;
  if (!appBuilds && !path.startsWith(`/v1/apps/${app}/appStoreVersions?`)) throw new Error('Read outside this app inventory is forbidden');
  const response = await fetch('https://api.appstoreconnect.apple.com' + path,
    {headers:{Authorization:'Bearer '+jwt()},signal:AbortSignal.timeout(30000)});
  if (!response.ok) throw new Error(`Apple inventory HTTP ${response.status}`);
  return response.json();
}
const builds = [];
let path = `/v1/builds?filter[app]=${app}&include=preReleaseVersion&limit=100&sort=-uploadedDate`;
do {
  const response = await get(path);
  const releases = new Map((response.included ?? []).map(value => [value.id,value.attributes.version]));
  for (const build of response.data) builds.push({id:build.id,buildNumber:build.attributes.version,
    version:releases.get(build.relationships?.preReleaseVersion?.data?.id),
    processingState:build.attributes.processingState,expired:build.attributes.expired,
    expirationDate:build.attributes.expirationDate});
  path = response.links?.next?.replace('https://api.appstoreconnect.apple.com','');
} while (path);
const versions = (await get(`/v1/apps/${app}/appStoreVersions?limit=20`)).data.map(value =>
  ({id:value.id,version:value.attributes.versionString,state:value.attributes.appStoreState}));
const numbers = builds.map(value => Number(value.buildNumber)).filter(Number.isSafeInteger);
const report = {checkedAt:new Date().toISOString(),readOnly:true,app,builds,versions,nextBuildNumber:Math.max(0,...numbers)+1};
await fs.mkdir('DerivedData/ReleaseInventory',{recursive:true});
await fs.writeFile('DerivedData/ReleaseInventory/inventory.json',JSON.stringify(report,null,2));
console.log(JSON.stringify(report));
