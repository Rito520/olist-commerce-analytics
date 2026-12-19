const fs=require('fs'),vm=require('vm'),assert=require('assert')
const nodes={},ctx={document:{getElementById:k=>nodes[k]??={}}}
vm.createContext(ctx)
vm.runInContext(fs.readFileSync('dashboard.html','utf8').split('<script>')[1].split('</script>')[0],ctx)
for(let [expr,expected] of [['show(0)','62.42%'],['after=true;show(0)','19.44%'],['show(1)','13,221,498.11'],['metric="orders";show(1)','6,351'],['show(2)','2,801'],['show(3)','beleza_saude'],['limit=999;show(3)','unknown']]){
vm.runInContext(expr,ctx);assert((nodes.cards.innerHTML+nodes.view.innerHTML).includes(expected));console.log(expr,'OK')}
