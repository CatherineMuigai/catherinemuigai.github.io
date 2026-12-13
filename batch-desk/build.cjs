const fs=require('node:fs'),path=require('node:path');
const root=__dirname,r=x=>fs.readFileSync(path.join(root,'source',x),'utf8');
const script=r('core.cjs')+'\nconst SAMPLE='+JSON.stringify(r('sample.csv'))+';\n'+r('interface.js');
if(/<\/script/i.test(script))throw Error('Embedded closing script tag; escape source before packaging.');
fs.writeFileSync(path.join(root,'index.html'),r('template.html').replace('<!--SCRIPT-->',()=>'<script>\n'+script+'\n</script>'));
