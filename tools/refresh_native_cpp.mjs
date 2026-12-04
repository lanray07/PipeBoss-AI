import fs from 'node:fs/promises';
import path from 'node:path';
import crypto from 'node:crypto';

const localizedDrafts = process.env.CPP_LOCALIZED_DRAFTS === 'true';
const root = localizedDrafts ? 'AppStoreAssets/CustomProductPages/NativeLocalizedDraft-2026-12-04' : 'AppStoreAssets/CustomProductPages/NativeEnglish-2026-12-04';
const pkg = JSON.parse(await fs.readFile(`${root}/package.json`, 'utf8'));
const requestedLocales = (process.env.CPP_LOCALES ?? '').split(',').map(value=>value.trim()).filter(Boolean);
if(requestedLocales.some(locale=>!pkg.locales.includes(locale))) throw Error('Requested locale is outside the validated package');
if(requestedLocales.length) {
  pkg.locales=pkg.locales.filter(locale=>requestedLocales.includes(locale));
  pkg.assets=pkg.assets.filter(row=>row.locales.some(locale=>pkg.locales.includes(locale)));
}
const apply = process.env.CPP_NATIVE_APPLY === 'true';
const verifyPlacements = process.env.CPP_VERIFY_PLACEMENTS === 'true';
if(apply && verifyPlacements) throw Error('Choose mutation or read-only placement verification');
const privateKey = Buffer.from(process.env.APP_STORE_CONNECT_API_KEY_BASE64 ?? '', 'base64').toString();
const appId = '6767889535';
const expected = new Map([
  ['Apprentice Plumbing Training', 'ea555748-77dc-4c6d-8e10-d0286807795e'],
  ['Plumbing Fault Diagnosis', 'f2035a62-ecd6-4883-a506-19dc5ca3558b'],
  ['Plumbing Tools and Heating', '2ff33b9e-419f-4319-8332-cd039663065b']
]);
const groups = {'APP_IPHONE_65':'IPHONE_FACE_ID_LARGE_PROFILE', 'APP_IPHONE_67':'IPHONE_DYNAMIC_ISLAND_LARGE_PROFILE', 'APP_IPAD_PRO_3GEN_129':'IPAD_13_PROFILE'};
const relation = (type,id) => ({data:{type,id}});
const report = {draftOnly:true, submitted:false, apply, nativeLanguage:pkg.nativeLanguage,
  locales:pkg.locales, translationReviewRequired:localizedDrafts, releaseEligible:false, duoUpdated:false, images:[], pages:[]};
let libraryImages;
function reviewImage(row) {
  const matches=libraryImages.filter(image=>image.attributes.fileName===row.fileName && image.attributes.fileSize===row.fileSize);
  return matches.find(image=>['PREPARE_FOR_SUBMISSION','APPROVED'].includes(image.attributes.state))
    ?? matches.find(image=>image.attributes.state==='COMPLETE' && image.attributes.specId && image.attributes.imageAsset)
    ?? matches.find(image=>image.attributes.state!=='FAILED') ?? matches[0];
}
const out = 'AppStoreAssets/CustomProductPages/native-refresh-report.json';
const save = () => fs.writeFile(out,JSON.stringify(report,null,2));
function token() {
  const now = Math.floor(Date.now()/1000);
  const data = [{alg:'ES256',kid:process.env.APP_STORE_CONNECT_API_KEY_ID,typ:'JWT'},
    {iss:process.env.APP_STORE_CONNECT_API_ISSUER_ID,iat:now,exp:now+1200,aud:'appstoreconnect-v1'}]
    .map(v=>Buffer.from(JSON.stringify(v)).toString('base64url')).join('.');
  return `${data}.${crypto.sign('sha256',Buffer.from(data),{key:privateKey,dsaEncoding:'ieee-p1363'}).toString('base64url')}`;
}
async function api(url, method='GET', body) {
  if (!/^\/v1\/(apps|appCustomProductPages|appCustomProductPageVersions|appCustomProductPageLocalizations|appAssetLibraries|appAssetLibraryImages|appAssetLibraryRefData|appAssetLibraryPlacements|appAssetLibraryPlacementOrderingRequests)(\/|\?|$)/.test(url)) throw Error('Endpoint outside draft asset scope');
  if (!apply && method !== 'GET') throw Error('Read-only run');
  const response = await fetch(`https://api.appstoreconnect.apple.com${url}`, {method,
    headers:{Authorization:`Bearer ${token()}`,'Content-Type':'application/json'},body:body ? JSON.stringify(body):undefined});
  const text = await response.text();
  if (!response.ok) {
    let details;try {details=JSON.parse(text).errors?.map(({status,code,title,detail})=>({status,code,title,detail}));}catch{}
    throw Error(`${method} ${url}: ${response.status} ${JSON.stringify(details)}`);
  }
  return text ? JSON.parse(text):null;
}
async function list(url) {
  const result=[];
  do {const response=await api(url);result.push(...response.data);url=response.links?.next?.replace('https://api.appstoreconnect.apple.com','');} while(url);
  return result;
}
async function ready(image) {
  for(let attempt=0;attempt<30;attempt++) {
    if (['PREPARE_FOR_SUBMISSION','APPROVED'].includes(image.attributes.state)) return image;
    if (image.attributes.state==='COMPLETE' && image.attributes.specId && image.attributes.imageAsset) return image;
    if (image.attributes.state==='FAILED') throw Error(`Image processing failed: ${image.id}`);
    await new Promise(resolve=>setTimeout(resolve,2000));
    image=(await api(`/v1/appAssetLibraryImages/${image.id}`)).data;
  }
  throw Error('Image processing did not finish within the bounded wait');
}
async function upload(row, library) {
  if (localizedDrafts) {
    const image=reviewImage(row);
    if(!image) throw Error(`Verified review image has not finished uploading: ${row.fileName}`);
    return ready(image);
  }
  const referenceName=`native-en-${row.sha256}`;
  const existing=await list(`/v1/appAssetLibraries/${library}/images?filter[referenceName]=${encodeURIComponent(referenceName)}&limit=200`);
  const match=existing.find(image=>image.attributes.referenceName===referenceName && ['PREPARE_FOR_SUBMISSION','APPROVED'].includes(image.attributes.state));
  if(match) return match;
  const bytes=await fs.readFile(path.join(root,row.path));
  let image=(await api('/v1/appAssetLibraryImages','POST',{data:{type:'appAssetLibraryImages',attributes:{fileName:row.fileName,fileSize:bytes.length,category:'APP_SCREENSHOTS_AND_PREVIEWS',referenceName},relationships:{assetLibrary:relation('appAssetLibraries',library)}}})).data;
  for(const op of image.attributes.uploadOperations??[]) {
    const url=new URL(op.url);
    if(url.protocol!=='https:' || !/\.(apple\.com|icloud\.com)$/.test(url.hostname)) throw Error('Unexpected upload destination');
    const response=await fetch(url,{method:op.method,headers:Object.fromEntries((op.requestHeaders??[]).map(v=>[v.name,v.value])),body:bytes.subarray(op.offset,op.offset+op.length)});
    if(!response.ok) throw Error(`Apple image transfer failed: ${response.status}`);
  }
  image=(await api(`/v1/appAssetLibraryImages/${image.id}`,'PATCH',{data:{type:'appAssetLibraryImages',id:image.id,attributes:{uploaded:true}}})).data;
  return ready(image);
}
try {
  if(pkg.duoIncluded || pkg.assets.length<12) throw Error('Invalid native package scope');
  if(localizedDrafts) {
    if(!pkg.reviewOnly || !pkg.libraryOnly || pkg.releaseEligible || pkg.nativeLanguage!=='multiple' || pkg.locales.some(locale=>locale.startsWith('en-'))) throw Error('Translated assets must stay in unsubmitted review drafts');
  } else if(pkg.nativeLanguage!=='en' || pkg.assets.length>48 || pkg.locales.some(locale=>!['en-GB','en-US','en-CA','en-AU'].includes(locale))) throw Error('Package exceeds validated English native scope');
  for(const row of pkg.assets) {
    if(!groups[row.displayType] || path.isAbsolute(row.path) || row.path.split(/[\\/]/).includes('..')) throw Error('Invalid package path or display');
    if(localizedDrafts) {
      if(row.fileName!==`native-review-${row.sha256}.png` || !/^[a-f0-9]{64}$/.test(row.sha256) || !row.nativeLanguage) throw Error('Invalid localized upload identity');
    } else {
      const data=await fs.readFile(path.join(root,row.path));
      row.fileSize=data.length;
      if(data.subarray(0,8).toString('hex')!=='89504e470d0a1a0a' || data.readUInt32BE(16)!==row.width || data.readUInt32BE(20)!==row.height || data[25]!==2 || crypto.createHash('sha256').update(data).digest('hex')!==row.sha256) throw Error('Package asset verification failed');
    }
  }
  for(const locale of pkg.locales) for(const display of Object.keys(groups)) {
    const indices=pkg.assets.filter(row=>row.locales.includes(locale)&&row.displayType===display).map(row=>row.screenshotIndex??Number(row.fileName.slice(0,2))).sort();
    if(indices.join(',')!=='1,2,3,4') throw Error('Incomplete localized native screenshot sequence');
  }
  const library=(await api(`/v1/apps/${appId}/assetLibrary`)).data.id;
  if(localizedDrafts || verifyPlacements) libraryImages=await list(`/v1/appAssetLibraries/${library}/images?filter[category]=APP_SCREENSHOTS_AND_PREVIEWS&limit=200`);
  if(localizedDrafts) report.assetAvailability=pkg.assets.map(row=>({fileName:row.fileName,
    state:reviewImage(row)?.attributes.state??'NOT_UPLOADED', stateDetails:reviewImage(row)?.attributes.stateDetails??null,
    id:reviewImage(row)?.id, specId:reviewImage(row)?.attributes.specId,
    dimensions:reviewImage(row)?.attributes.imageAsset?{width:reviewImage(row).attributes.imageAsset.width,height:reviewImage(row).attributes.imageAsset.height}:null}));
  const reference=await api('/v1/appAssetLibraryRefData');
  await fs.writeFile('AppStoreAssets/CustomProductPages/native-ref-data.json',JSON.stringify(reference,null,2));
  const pages=await list(`/v1/apps/${appId}/appCustomProductPages?limit=200`);
  // Validate every target state before uploading or changing any placements.
  const targets=[];
  for(const spec of pkg.pages) {
    const page=pages.find(page=>page.attributes.name===spec.name);
    if(!page || !expected.has(spec.name)) throw Error('Expected existing custom page was not found');
    const versions=await list(`/v1/appCustomProductPages/${page.id}/appCustomProductPageVersions?limit=50`);
    const version=versions.find(version=>version.id===expected.get(spec.name));
    if(version?.attributes.state!=='PREPARE_FOR_SUBMISSION') throw Error('Refusing to change a submitted page');
    const locales=await list(`/v1/appCustomProductPageVersions/${version.id}/appCustomProductPageLocalizations?limit=200`);
    for(const locale of pkg.locales) {
      const loc=locales.find(loc=>loc.attributes.locale===locale);
      if(!loc) throw Error('Expected existing English localization was not found');
      const placements=(await api(`/v1/appCustomProductPageLocalizations/${loc.id}/placements?include=image&sort=placementGroupPosition&limit=200`)).data;
      targets.push({spec,version,loc,placements});
      report.pages.push({name:spec.name,locale,versionId:version.id,localizationId:loc.id,state:version.attributes.state,existingGroups:[...new Set(placements.map(p=>p.attributes.placementGroup))]});
    }
  }
  await save();
  if(!apply) {
    if(verifyPlacements) {
      for(const {spec,loc,placements} of targets) {
        for(const [display,group] of Object.entries(groups)) {
          const actual=placements.filter(p=>p.attributes.placementGroup===group && p.attributes.placementType==='APP_SCREENSHOT');
          if(actual.length!==3) throw Error('Read-only verification found an incomplete screenshot group');
          for(const [index,number] of spec.order.entries()) {
            const row=pkg.assets.find(row=>row.locales.includes(loc.attributes.locale) && row.displayType===display && (row.screenshotIndex??Number(row.fileName.slice(0,2)))===number);
            const image=libraryImages.find(image=>image.id===actual[index].relationships?.image?.data?.id);
            const usable=image && (['PREPARE_FOR_SUBMISSION','APPROVED'].includes(image.attributes.state) ||
              image.attributes.state==='COMPLETE' && image.attributes.specId && image.attributes.imageAsset);
            const identityMatches=localizedDrafts ? image?.attributes.fileName===row.fileName : image?.attributes.referenceName===`native-en-${row.sha256}`;
            if(!usable || !identityMatches || actual[index].attributes.stateDetails ||
                image.attributes.fileSize!==row.fileSize || image.attributes.imageAsset?.width!==row.width ||
                image.attributes.imageAsset?.height!==row.height) throw Error('Read-only image identity/order verification failed');
          }
        }
        if(loc.attributes.promotionalText!==spec.promotionalTextByLocale[loc.attributes.locale]) throw Error('Read-only promotional text verification failed');
        Object.assign(report.pages.find(page=>page.localizationId===loc.id),{verified:true,nativeScreenshots:9});
      }
      report.readOnlyPlacementsVerified=true;
      await save();
    }
    console.log(JSON.stringify({readOnly:true,targets:targets.length,placementsVerified:verifyPlacements,groups:report.pages[0]?.existingGroups}));process.exit(0);
  }
  const images=new Map();
  for(const row of pkg.assets) {
    const image=await upload(row,library);
    if(image.attributes.imageAsset.width!==row.width || image.attributes.imageAsset.height!==row.height) throw Error('Processed image has unexpected dimensions');
    images.set(row.path,image);
    report.images.push({sha256:row.sha256,id:image.id,state:image.attributes.state,specId:image.attributes.specId});await save();
  }
  for(const target of targets) {
    const {spec,loc}=target;
    // Check again immediately before each draft edit.
    const currentVersion=(await api(`/v1/appCustomProductPageVersions/${target.version.id}`)).data;
    if(currentVersion.attributes.state!=='PREPARE_FOR_SUBMISSION') throw Error('Page state changed during upload');
    let placements=(await api(`/v1/appCustomProductPageLocalizations/${loc.id}/placements?include=image&sort=placementGroupPosition&limit=200`)).data;
    for(const [display,group] of Object.entries(groups)) {
      const rows=spec.order.map(index=>pkg.assets.find(row=>row.locales.includes(loc.attributes.locale) && row.displayType===display && (row.screenshotIndex??Number(row.fileName.slice(0,2)))===index));
      const ordered=[];
      for(const row of rows) {
        const image=images.get(row.path);
        let placement=placements.find(p=>p.attributes.placementGroup===group && p.relationships?.image?.data?.id===image.id);
        if(!placement) placement=(await api('/v1/appAssetLibraryPlacements','POST',{data:{type:'appAssetLibraryPlacements',attributes:{placementType:'APP_SCREENSHOT',placementGroup:group},relationships:{image:relation('appAssetLibraryImages',image.id),appCustomProductPageLocalization:relation('appCustomProductPageLocalizations',loc.id)}}})).data;
        ordered.push({type:'appAssetLibraryPlacements',id:placement.id});
      }
      for(const old of placements.filter(p=>p.attributes.placementType==='APP_SCREENSHOT' && p.attributes.placementGroup===group && !ordered.some(v=>v.id===p.id))) await api(`/v1/appAssetLibraryPlacements/${old.id}`,'DELETE');
      await api('/v1/appAssetLibraryPlacementOrderingRequests','POST',{data:{type:'appAssetLibraryPlacementOrderingRequests',attributes:{placementGroup:group},relationships:{orderedPlacements:{data:ordered},appCustomProductPageLocalization:relation('appCustomProductPageLocalizations',loc.id)}}});
      const actual=(await api(`/v1/appCustomProductPageLocalizations/${loc.id}/placements?sort=placementGroupPosition&limit=200`)).data.filter(p=>p.attributes.placementGroup===group);
      if(actual.length!==3 || actual.some((p,i)=>p.id!==ordered[i].id || p.attributes.stateDetails)) throw Error('Readback did not verify exact image order');
    }
    const promotionalText=spec.promotionalTextByLocale[loc.attributes.locale];
    if(!promotionalText || [...promotionalText].length>170) throw Error('Missing or oversized regional promotional text');
    await api(`/v1/appCustomProductPageLocalizations/${loc.id}`,'PATCH',{data:{type:'appCustomProductPageLocalizations',id:loc.id,attributes:{promotionalText}}});
    const verifiedLocale=(await api(`/v1/appCustomProductPageLocalizations/${loc.id}`)).data;
    if(verifiedLocale.attributes.promotionalText!==promotionalText) throw Error('Promotional text readback mismatch');
    const entry=report.pages.find(p=>p.localizationId===loc.id);entry.verified=true;entry.nativeScreenshots=9;await save();
    console.log(`${spec.name}: ${loc.attributes.locale} native screenshots verified`);
  }
} catch(error) {report.error=error.message;await save();throw error;}
