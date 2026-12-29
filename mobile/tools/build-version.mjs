import {existsSync,readFileSync,writeFileSync} from 'node:fs'

// Seul le numéro de la version Unified est embarqué dans l’application mobile.
const {build}=JSON.parse(readFileSync(new URL('../release73.json',import.meta.url),'utf8'))
if(!Number.isSafeInteger(build)||build<10000)throw Error('Numéro de version Unified invalide')
const version=[Math.floor(build/10000),Math.floor(build/100)%100,build%100].join('.')
const file=new URL('../public/build.js',import.meta.url)
const contents="// Généré par build-version.mjs à partir du manifeste Unified.\nexport const appVersion='"+version+"'\n"
if(!existsSync(file)||readFileSync(file,'utf8').replaceAll('\r\n','\n')!==contents)writeFileSync(file,contents)
