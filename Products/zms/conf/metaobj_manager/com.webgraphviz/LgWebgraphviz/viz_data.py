## Script (Python) "LgWebgraphviz.viz_data"
##bind container=container
##bind context=context
##bind namespace=
##bind script=script
##bind subpath=traverse_subpath
##parameters=zmscontext=None,options=None
##title=py: Webgraphviz (data)
##
# --// viz_data //--

request = context.REQUEST
db = zmscontext.db
records = db.attr('records')
zmscontext.sort_list(records,'col_id')
depth = int(request.get('depth',2))
viz = request.get('viz',None)

def visit_incoming(node,col_ids,level=0):
  l = []
  for record in filter(lambda x:x['to_title']==node,records):
    if record['col_id'] not in col_ids.keys():
      col_ids[record['col_id']] = True
      l.append(record)
      if level+1 < depth:
        l.extend(visit_incoming(record['from_title'],col_ids,level+1))
  return l

def visit_outgoing(node,col_ids,level=0):
  l = []
  for record in filter(lambda x:x['from_title']==node,records):
    if record['col_id'] not in col_ids.keys():
      col_ids[record['col_id']] = True
      l.append(record)
      if level+1 < depth:
        l.extend(visit_outgoing(record['to_title'],col_ids,level+1))
  return l

def add_relations(inout):
  l = []
  elements = {}
  for record in inout:
    for key in ['from_title','to_title']:
      elements[record[key]] = 1
  elements = elements.keys()
  # elements.sort()
  for from_title in elements:
    for to_title in elements:
      for record in filter(lambda x:x['from_title']==from_title and x['to_title']==to_title,records):
        if record not in inout:
          l.append(record)
  return l

l = []
l.append('digraph G {')
l.append('graph [fontname="arial"];')
l.append('node [fontname="arial"];')
l.append('edge [fontname="arial"];')

elements = {}
for element in zmscontext.attr('viz_elements'):
  elements[element] = {'style':'filled','shape':'box','URL':'?depth=%i&amp;viz=%s'%(depth,element)}

if viz is not None:
  d = elements.get(viz,{})
  d['fillcolor'] = 'lime'
  elements[viz] = d
  col_ids = {}
  inout = visit_incoming(viz,col_ids) + visit_outgoing(viz,col_ids)
  records = inout + add_relations(inout)

displayed = {}
for record in records:
  displayed[record['from_title']] = True
  displayed[record['to_title']] = True
  l.append('"%s" -> "%s" [%s];'%(record['from_title'],record['to_title'],record['style']))

for element in filter(lambda x:x in displayed.keys(),elements.keys()):
  styles = elements[element]
  l.append('"%s" [%s];'%(element,' '.join(map(lambda x:'%s="%s"'%(x,styles[x]),styles.keys())))) 

l.append('}')
return '\n'.join(l)

# --// /viz_data //--
