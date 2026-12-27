// Uniquement sur la base de démonstration de la boucle locale.
import {relay} from './relay.mjs'
const demo=relay('.local/demo71.sqlite')
try{
  const {session}=demo.request('/api/join','',{pin:demo.pairLocal()})
  if(!process.stdout.isTTY&&process.argv[2]==='--pipe')process.stdout.write(session)
}finally{demo.close()}
