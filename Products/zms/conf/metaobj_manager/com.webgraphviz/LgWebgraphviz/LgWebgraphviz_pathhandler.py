## Script (Python) "LgWebgraphviz_pathhandler"
##bind container=container
##bind context=context
##bind namespace=
##bind script=script
##bind subpath=traverse_subpath
##parameters=
##title=PathHandler
##
# --// LgWebgraphviz_pathhandler //--

zmscontext = context
db = zmscontext.db
request = context.REQUEST
lang = request.get('lang',zmscontext.getPrimaryLanguage())
path = request['path_']
els = path.split('|')
action = els[0]

if action=='download':
  content_type = els[1]
  content_disposition = els[2]
  RESPONSE = request.RESPONSE
  RESPONSE.setHeader('Content-Type', 'text/plain; charset=utf-8')
  RESPONSE.setHeader('Content-Type', content_type)
  RESPONSE.setHeader('Content-Disposition', content_disposition)
  value = request['value_']
  value = value.replace('<<','&lt;&lt;')
  value = value.replace('>>','&gt;&gt;')
  return value

elif action=='export':
  return zmscontext.attr('viz_data')

elif action=='import':
  records = []
  data = request.get('data')
  if data is None:
    data = request['file'].read()
  for line in data.split('\n'):
    delimiter = '->'
    i = line.find(delimiter)
    if i > 0:
      style = ''
      if line.find('[') < line.find(']'):
        style = line[line.find('[')+1:line.find(']')]
        line = line[:line.find('[')]
      from_title = line[:i].replace('"','').replace(';','').strip()
      to_title = line[i+len(delimiter):].replace('"','').replace(';','').strip()
      records.append({'col_id':str(zmscontext.getSequence().nextVal()),'from_title':from_title,'to_title':to_title,'style':style})
    db.setObjProperty('records',records,lang)
  return records

return path

# --// /LgWebgraphviz_pathhandler //--
