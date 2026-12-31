// Desktop adaptation of the supplied server/routes/music.ts and PlayerContext.
import {createRequire} from "node:module";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {createInterface} from "node:readline";
import {mapUpNextTracks,mapRelatedTracks,filterRelatedRadioTracks} from "./server/services/ytMusicMapper.ts";
const require=createRequire(path.join(process.env.DJK_MEDIA_DIR||path.join(process.env.LOCALAPPDATA,"DJKefka","musicle"),"package.json"));
const {Innertube}=await import(pathToFileURL(require.resolve("youtubei.js")));
const yt=await Innertube.create({generate_session_locally:true,retrieve_player:false});
async function radio(seed){
if(!/^[\w-]{11}$/.test(seed))throw Error("Bad id");
let tracks=[];
try{tracks=filterRelatedRadioTracks(seed,mapUpNextTracks(await yt.music.getUpNext(seed)))}catch(e){console.error(e.message)}
if(tracks.filter(t=>t.videoId!==seed).length<2){
 try{tracks=filterRelatedRadioTracks(seed,[...tracks,...mapRelatedTracks(await yt.music.getRelated(seed))])}catch(e){console.error(e.message)}
}
const seen=new Set([seed]);
const batch=[];
for(const t of tracks){
 if(!/^[\w-]{11}$/.test(t.videoId)||seen.has(t.videoId))continue;
 seen.add(t.videoId);
 batch.push({id:t.videoId,title:t.title,artist:t.artists.map(a=>a.name).join(", "),source:"Musicle"});
 if(batch.length>=12)break
}
return batch;
}

async function songs(query){
  const page=await yt.music.search(query,{type:"song"});
  return (page.songs?.contents||[]).slice(0,12).map(t=>({
    id:t.id, title:t.title, channel:t.artists?.[0]?.name,
    duration:t.duration?.seconds, artists:t.artists?.map(a=>a.name)
  })).filter(t=>t.channel && t.title && /^[\w-]{11}$/.test(t.id));
}
// Mood, genre and game requests come from public playlists people already curated.
async function playlist(query){
  const found=await yt.music.search(query,{type:"playlist"});
  const lists=(found.playlists?.contents||[]).slice(0,2);
  const pages=await Promise.allSettled(lists.map(l=>yt.music.getPlaylist(l.id)));
  const rows=new Map();
  for(const page of pages){
    if(page.status!=="fulfilled")continue;
    for(const t of [...(page.value.items||[])].slice(0,30)){
      const names=(t.artists||t.authors||[]).map(a=>a.name);
      if(/^[\w-]{11}$/.test(t.id||"")&&t.title&&names.length&&!rows.has(t.id))
        rows.set(t.id,{id:t.id,title:String(t.title),channel:names[0],artists:names,duration:t.duration?.seconds});
    }
  }
  return [...rows.values()];
}
// Videos to watch, not songs: the ordinary YouTube search.
async function videos({query,newest}){
  const page=await yt.search(query,{type:"video",...(newest?{sort_by:"upload_date"}:{})});
  return [...(page.videos||page.results||[])].filter(v=>/^[\w-]{11}$/.test(v.id||v.video_id||"")).slice(0,12).map(v=>({
    id:v.id||v.video_id, title:String(v.title??""), channel:v.author?.name||"",
    length:v.duration?.text||String(v.length_text??""), when:String(v.published??"")
  }));
}
const ops={songs,radio,playlist,videos};
if(process.argv[2]){
  console.log(JSON.stringify(await radio(process.argv[2])));
}else{
  const lines=createInterface({input:process.stdin,crlfDelay:Infinity});
  lines.on("line",async line=>{
    const {id,op,value}=JSON.parse(line);
    try {
      const rows=await ops[op](value);
      console.log(JSON.stringify({id,rows}));
    } catch {
      console.log(JSON.stringify({id,error:true}));
    }
  });
  // Let Node drain its output and close Windows pipe handles when the desktop exits.
}
