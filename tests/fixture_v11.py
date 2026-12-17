import sys,zipfile,json
from pathlib import Path
out=Path(sys.argv[1])
def msg(id,text,parent=None):
    return dict(id=id,parent=parent,message=dict(author=dict(role='user' if not parent else 'assistant'),create_time=1700000000,content=dict(content_type='text',parts=[text])))
def chat(id):
    return dict(id=id,conversation_id=id,title='Example '+id,create_time=1700000000,update_time=1700000001,mapping={'root':msg('root','demo library '+id),'leaf':msg('leaf','violet keepsake','root')})
def save(name,rows):
    with zipfile.ZipFile(out/(name+'.zip'),'w') as z:
        z.writestr('conversations-000.json',json.dumps(rows))
c=chat('one')
save('base',[c]+[chat('sample'+str(i)) for i in range(155)])
c['mapping']['other']=msg('other','new alternate','root')
c['mapping']['extra']=msg('extra','additional message','other')
c['mapping']['extra']['message']['metadata']={'attachments':[{'name':'note.txt'}]}
c['conversation_template_id']='g-p-changed'
save('next',[c,chat('new')])
del c['mapping']['leaf']
save('short',[c])
