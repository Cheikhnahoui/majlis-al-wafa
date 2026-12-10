const http=require("http"),fs=require("fs"),path=require("path");
const root=path.resolve(process.argv[2]),port=+process.argv[3];
const T={".html":"text/html; charset=utf-8",".js":"text/javascript",".css":"text/css",".json":"application/json",".ogg":"audio/ogg",".webp":"image/webp",".png":"image/png",".jpg":"image/jpeg",".svg":"image/svg+xml",".md":"text/plain; charset=utf-8"};
http.createServer((q,s)=>{let p=decodeURIComponent(q.url.split("?")[0]);if(p.endsWith("/"))p+="index.html";
const f=path.join(root,p);if(!f.startsWith(root)||!fs.existsSync(f)||fs.statSync(f).isDirectory()){s.writeHead(404);return s.end("404")}
const size=fs.statSync(f).size,ct=T[path.extname(f).toLowerCase()]||"application/octet-stream",m=/bytes=(\d*)-(\d*)/.exec(q.headers.range||"");
if(m){const a=m[1]?+m[1]:size-+m[2],b=m[1]&&m[2]?+m[2]:size-1;s.writeHead(206,{"Content-Type":ct,"Content-Range":`bytes ${a}-${b}/${size}`,"Content-Length":b-a+1,"Accept-Ranges":"bytes","Cache-Control":"no-store"});return fs.createReadStream(f,{start:a,end:b}).pipe(s)}
s.writeHead(200,{"Content-Type":ct,"Content-Length":size,"Accept-Ranges":"bytes","Cache-Control":"no-store"});fs.createReadStream(f).pipe(s)}).listen(port,"127.0.0.1",()=>console.log("serving",root,"on",port));
