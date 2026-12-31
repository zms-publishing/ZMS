## Script (Python) "LgWebgraphviz.viz_elements"
##bind container=container
##bind context=context
##bind namespace=
##bind script=script
##bind subpath=traverse_subpath
##parameters=zmscontext=None,options=None
##title=py: Webgraphviz (distinct elements)
##
# --// viz_elements //--

l = []
request = context.REQUEST
db = zmscontext.db
records = db.attr('records')
for record in records:
  for key in ['from_title','to_title']:
    if record.get(key) and record.get(key) not in l:
      l.append(record.get(key))
l.sort()
return l

# --// /viz_elements //--
