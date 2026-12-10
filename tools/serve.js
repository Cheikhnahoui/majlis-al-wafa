const http=require("http"),fs=require("fs"),path=require("path");
const root=path.resolve(process.argv[2]),port=+process.argv[3];
const T={".html":"text/html; charset=utf-8",".js":"text/javascript",".css":"text/css",".json":"application/json",".ogg":"audio/ogg",".webp":"image/webp",".png":"image/png",".jpg":"image/jpeg",".svg":"image/svg+xml",".md":"text/plain; charset=utf-8"};
http.createServer((q,s)=>{let p=decodeURIComponent(q.url.split("?")[0]);if(p.endsWith("/"))p+="index.html";
const f=path.join(root,p);if(!f.startsWith(root)||!fs.existsSync(f)||fs.statSync(f).isDirectory()){s.writeHead(404);return s.end("404")}
s.writeHead(200,{"Content-Type":T[path.extname(f).toLowerCase()]||"application/octet-stream","Cache-Control":"no-store"});fs.createReadStream(f).pipe(s)}).listen(port,"127.0.0.1",()=>console.log("serving",root,"on",port));
