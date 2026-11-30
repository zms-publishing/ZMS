"""
ZMSMetacmdProvider.py - ZMS Meta-Command Provider

Defines ZMSMetacmdProvider for command and action metadata registration.
It registers custom ZMI actions, toolbar commands, and context-menu entries
for admin interfaces.

License: GNU General Public License v2 or later,
Organization: ZMS Publishing
"""

# Imports.
from DateTime import DateTime
from Products.PageTemplates.PageTemplateFile import PageTemplateFile
from ZPublisher import zpublish
import copy
import os
from zope.interface import implementer
# Product Imports.
from Products.zms import standard
from Products.zms import csrfutil
from Products.zms import zopeutil
from Products.zms import IZMSMetacmdProvider, IZMSConfigurationProvider, IZMSRepositoryProvider
from Products.zms import ZMSItem


# Example code.
dtmlExampleCode = '<!-- @deprecated -->'

pageTemplateExampleCode = \
  '<!DOCTYPE html>\n' + \
  '<html lang="en">\n' + \
  '<head tal:replace="structure python:here.zmi_html_head(here,request)">zmi_html_head</head>\n' + \
  '<body class="zmi">\n' + \
  '<header tal:replace="structure python:here.zmi_body_header(here,request)">zmi_body_header</header>\n' + \
  '<div id="zmi-tab">\n' + \
  '<tal:block tal:replace="structure python:here.zmi_breadcrumbs(here,request)">zmi_breadcrumbs</tal:block >\n' + \
  '<script>\n' + \
  '</script>\n' + \
  '<div>\n' + \
  '<footer tal:replace="structure python:here.zmi_body_footer(here,request)">zmi_body_footer</footer>\n' + \
  '</body>\n' + \
  '</html>\n'

pyScriptExampleCode = \
  '# Example code:\n' + \
  '\n' + \
  '# Import a standard function, and get the HTML request and response objects.\n' + \
  'from Products.PythonScripts.standard import html_quote\n' + \
  'request = container.REQUEST\n' + \
  'RESPONSE =  request.RESPONSE\n' + \
  '\n' + \
  '# Return a string identifying this script.\n' + \
  'p = []\n' + \
  'p.append("This is the Python Script %s" % script.getId())\n' + \
  'p.append("in %s" % container.absolute_url())\n' + \
  'return "\\n".join(p)\n' + \
  ''


@implementer(
        IZMSConfigurationProvider.IZMSConfigurationProvider,
        IZMSMetacmdProvider.IZMSMetacmdProvider,
        IZMSRepositoryProvider.IZMSRepositoryProvider)
class ZMSMetacmdProvider(
        ZMSItem.ZMSItem):
    """Provider for configurable meta-commands and their repository/xml sync."""

    meta_type = 'ZMSMetacmdProvider'
    zmi_icon = "fas fa-wrench"
    icon_clazz = zmi_icon

    # Management Options.
    manage_options_default_action = '../manage_customize'
    def manage_options(self):
      """Handle the ZMI action 'manage_options'."""
      return [self.operator_setitem( x, 'action', '../'+x['action']) for x in  copy.deepcopy(self.aq_parent.manage_options())]

    manage_sub_options__roles__ = None
    def manage_sub_options(self):
      """Handle the ZMI action 'manage_sub_options'."""
      return (
        {'label': 'TAB_METACMD','action': 'manage_main'},
        )

    # Management Interface.
    manage = PageTemplateFile('zpt/ZMSMetacmdProvider/manage_main', globals()) 
    manage_main = PageTemplateFile('zpt/ZMSMetacmdProvider/manage_main', globals()) 
    manage_main_acquire = PageTemplateFile('zpt/ZMSMetacmdProvider/manage_main_acquire', globals()) 

    # Management Permissions.
    __administratorPermissions__ = (
      'manage_changeMetacmds', 'manage_main', 'manage_main_acquire'
    )
    __ac_permissions__=(
      ('ZMS Administrator', __administratorPermissions__),
    )


    def __init__(self, commands=[]):
      """Initialise the manager with a persistent copy of command definitions."""
      self.id = 'metacmd_manager'
      self.commands = copy.deepcopy(commands)


    def getMetaCmdReadmePath(self, id):
      """Return filesystem path to the readme.md of a meta-command folder."""
      pkg_home = os.path.dirname(standard.__file__)
      return os.path.join(pkg_home, 'conf', 'metacmd_manager', id, 'readme.md')


    def _get_metacmd_readme_container(self):
      """Return or lazily create the OFS.Folder 'metacmd_readme' inside metacmd_manager."""
      from OFS.Folder import Folder
      if not hasattr(self, 'metacmd_readme'):
        self._setObject('metacmd_readme', Folder('metacmd_readme'))
      return self.metacmd_readme


    def _get_metacmd_readme_object(self, id):
      """Return OFS.File for the metacmd readme, syncing from filesystem on first access.

      Uses aq_base to prevent Zope acquisition from returning unrelated objects
      (e.g. RequestContainer) when the file does not yet exist in the container.
      """
      file_id = id + '_readme'
      container = self._get_metacmd_readme_container()
      ob = getattr(container.aq_base, file_id, None)
      if ob is None:
        # Lazy one-time sync from core filesystem (bundled commands, dev mode).
        readme_fs_path = self.getMetaCmdReadmePath(id)
        if os.path.exists(readme_fs_path):
          with open(readme_fs_path, 'r', encoding='utf-8') as fh:
            self._set_metacmd_readme_object(id, fh.read())
          ob = getattr(container.aq_base, file_id, None)
      return ob


    def _set_metacmd_readme_object(self, id, content):
      """Create or replace the OFS.File readme for metacmd id inside metacmd_readme/."""
      from OFS.Image import File
      container = self._get_metacmd_readme_container()
      file_id = id + '_readme'
      if hasattr(container.aq_base, file_id):
        container._delObject(file_id)
      if isinstance(content, str):
        content = content.encode('utf-8')
      container._setObject(file_id, File(file_id, file_id, content, 'text/markdown'))


    def hasMetaCmdReadme(self, id):
      """Check whether a ZODB readme object exists for metacmd id."""
      if not id:
        return False
      return self._get_metacmd_readme_object(id) is not None


    def get_readme_path(self, REQUEST=None):
      """Resolve readme for ZMSItem.readme(): ZODB only for metacmd ids."""
      if REQUEST is None:
        REQUEST = self.REQUEST
      metacmd_id = REQUEST.get('id', '').strip()
      if metacmd_id:
        readme_ob = self._get_metacmd_readme_object(metacmd_id)
        if readme_ob:
          return ('zodb', readme_ob)
        return None  # not yet imported; no filesystem fallback at request time
      return super().get_readme_path(REQUEST)


    def provideRepository(self, ids=None):
      """
      Build repository export data for selected meta-commands.

      @param ids: Optional list of command ids to export.
      @type ids: C{list} | C{None}
      @return: Mapping keyed by command id.
      @rtype: C{dict}
      """
      r = {}
      if ids is None:
        ids = self.getMetaCmdIds()
      for id in ids:
        o = self.getMetaCmd(id)
        if o:
          d = {}
          if o.get('acquired'):
            d['id'] = id
            d['acquired'] = o['acquired']
          else:
            for k in [x for x in o if x not in ['bobobase_modification_time', 'data', 'home', 'meta_type']]:
              d[k] = o[k]
            try:
              ob = getattr(self, id)
            except:
              ob = None
            if ob:
              d['__icon__'] = ob.zmi_icon() if 'zmi_icon' in ob.__dict__ else 'fas fa-cog'
              d['__description__'] = ob.meta_type
              attr = {}
              attr['id'] = id
              attr['ob'] = ob
              attr['type'] = ob.meta_type
              d['Impl'] = [attr]
            # Include readme content so it travels with repository snapshots.
            readme_ob = self._get_metacmd_readme_object(id)
            if readme_ob:
              d['readme'] = readme_ob.data.decode('utf-8')
            else:
              readme_path = self.getMetaCmdReadmePath(id)
              if os.path.exists(readme_path):
                with open(readme_path, 'r', encoding='utf-8') as fh:
                  d['readme'] = fh.read()
          r[id] = d
      return r


    def updateRepository(self, r):
      """
      Import one command from repository payload and persist it locally.

      @param r: Repository record for one command.
      @type r: C{dict}
      @return: Imported command id.
      @rtype: C{str}
      """
      id = r['id']
      impl = r['Impl'][0]
      newId = id
      newAcquired = 0
      newPackage = r.get('package', '')
      newRevision = r.get('revision', '0.0.0')
      newName = r['name']
      newTitle = r.get('title', '')
      newMethod = impl['type']
      newData = impl['data']
      newExecution = 'execution' in r and r['execution']
      newDescription = r.get('description', '')
      newIconClazz = r.get('icon_clazz', '')
      newMetaTypes = r.get('meta_types',[])
      newRoles = r.get('roles',[])
      newNodes = r.get('nodes', '{$}')
      self.delMetacmd(id)
      newId = self.setMetacmd(None, newId, newAcquired, newPackage, newRevision, newName, newTitle, newMethod, \
        newData, newExecution, newDescription, newIconClazz, newMetaTypes, newRoles, \
        newNodes)
      if 'readme' in r:
        self._set_metacmd_readme_object(newId, r['readme'])
      return newId


    def translateRepositoryModel(self, r):
      """Translate repository records from Impl-based format into flat command maps."""
      l = []
      for k in r:
          v  = r[k]
          # map implementation
          impl = v['Impl'][0]
          v['meta_type'] = impl['type']
          v['data'] = impl['data']
          del v['Impl']
          l.append(v)
      return l

    def _importXml(self, item):
        """Import one command entry from parsed XML payload."""
        id = item['id']
        
        # Delete existing object.
        try: self.delMetacmd(id)
        except: pass
        
        # Initialize attributes of new object.
        newId = id
        newAcquired = 0
        newPackage = item.get('package','')
        newRevision = item.get('revision', '0.0.0')
        newName = item['name']
        newTitle = item.get('title', '')
        newMethod = item['meta_type']
        newExecution = ('execution' in item and item['execution']) or ('exec' in item and item['exec'])
        newDescription = item.get('description', '')
        newIconClazz = item.get('icon_clazz', '')
        newMetaTypes = item.get('meta_types',[])
        newRoles = item.get('roles',[])
        newNodes = item.get('nodes', '{$}')
        newData = item['data']
        
        # Return with new id.
        newId = self.setMetacmd(None, newId, newAcquired, newPackage, newRevision, newName, newTitle, newMethod, \
          newData, newExecution, newDescription, newIconClazz, newMetaTypes, newRoles, \
          newNodes)
        if 'readme' in item:
          self._set_metacmd_readme_object(newId, item['readme'])
        return newId


    def importXml(self, xml):
      """Import one or many command entries from XML text or file-like input."""
      v = standard.parseXmlString(xml)
      if isinstance(v, list):
        for item in v:
          id = self._importXml(item)
      else:
        id = self._importXml(v)

    def __get_metacmd__(self, id):
      """Return the raw command dict from C{self.commands} for the given id."""
      return ([x for x in self.commands if x['id']==id]+[None])[0]


    def delMetacmd(self, id):
      """Delete one meta-command definition and remove its underlying Zope object."""
      obs = self.commands
      old = [x for x in obs if x['id'] == id]
      if len(old) > 0:
        obs.remove(old[0])
      self.commands = obs
      self.commands = copy.deepcopy(self.commands) # Make persistent.
      
      # Remove Template.
      container = self.aq_parent
      zopeutil.removeObject(container, id)
      
      # Return with empty id.
      return ''


    def setMetacmd(self, id, newId, newAcquired, newPackage='', newRevision='0.0.0', newName='', newTitle='', newMethod=None, \
          newData=None, newExecution=0, newDescription='', newIconClazz='', newMetaTypes=[], \
          newRoles=['ZMSAdministrator'], newNodes='{$}'):
      """
      Create or update one meta-command and synchronise its implementation object.

      @return: Effective command id.
      @rtype: C{str}
      """
      obs = self.commands
      old = [x for x in obs if x['id'] in [id, newId]]
      if len(old) > 0:
        obs.remove(old[0])
      
      # Values.
      new = {}
      new['id'] = newId
      new['package'] = newPackage
      new['acquired'] = newAcquired
      new['revision'] = newRevision
      new['name'] = newName
      new['title'] = newTitle
      new['description'] = newDescription
      new['icon_clazz'] = newIconClazz
      new['meta_types'] = newMetaTypes
      new['roles'] = newRoles
      new['nodes'] = newNodes
      new['execution'] = newExecution
      obs.append(new)
      self.commands = copy.deepcopy(self.commands) # Make persistent.
      
      # Insert Object.
      if not newAcquired:
        container = self.getDocumentElement()
        if newMethod is None:
          newMethod = getattr(container, id).meta_type
        if id is None and newData is None:
          if newMethod in ['DTML Document', 'DTML Method']:
            newData = dtmlExampleCode
          elif newMethod == 'Page Template':
            newData = pageTemplateExampleCode 
          elif newMethod == 'Script (Python)':
            newData = pyScriptExampleCode
          elif newMethod == 'External Method':
            newData = ''
            newData += '# Example code:\n'
            newData += '\n'
            newData += 'def ' + newId + '( self):\n'
            newData += '  return "This is the external method ' + newId + '"\n'
        zopeutil.removeObject(container, id)
        zopeutil.removeObject(container, newId)
        object = zopeutil.addObject(container, newMethod, newId, newTitle, newData, permissions={'Authenticated':['View']}, force_save=True)
      
      # Return with new id.
      return newId


    @zpublish
    def getMetaCmdDescription(self, id):
      """
      Returns description of meta-command specified by ID.
      """
      metaCmd = self.getMetaCmd(id)
      return metaCmd.get('description', '')


    def getMetaCmd(self, id):
      """Return one fully-resolved meta-command, including object metadata and code."""
      obs = self.getMetaCmds(sort=False)
      # Filter by id.
      obs = [x for x in obs if x['id'] == id]
      # Not found!
      if len(obs) == 0:
        return None
      # Refresh Object.
      metaCmd = obs[0]
      if metaCmd.get('home',None)==None:
        return None
      if 'exec' in metaCmd:
        metaCmd['execution'] = metaCmd['exec']
        del metaCmd['exec']
      container = self.aq_parent
      src = zopeutil.getObject(metaCmd['home'], metaCmd['id'])
      newData = zopeutil.readObject(metaCmd['home'], metaCmd['id'], '')
      data = zopeutil.readObject(container, metaCmd['id'], '')
      acquiredExternalMethod = metaCmd.get('acquired',0) and src.meta_type=='External Method'
      if src is not None and (newData != data or acquiredExternalMethod):
        newId = metaCmd['id']
        newMethod = src.meta_type
        newTitle = '*** DO NOT DELETE OR MODIFY ***'
        zopeutil.removeObject(container, newId, removeFile=False)
        zopeutil.addObject(container, newMethod, ['',metaCmd['home'].getHome().getId()+'.'][acquiredExternalMethod]+newId, newTitle, newData, force_save=True)
      ob = zopeutil.getObject(container, metaCmd['id'])
      if ob is not None:
        metaCmd['meta_type'] = ob.meta_type
        metaCmd['data'] = zopeutil.readObject(container, metaCmd['id'], '')
        metaCmd['bobobase_modification_time'] = DateTime(ob._p_mtime)
      return metaCmd


    def getMetaCmdIds(self, sort=True):
      """Return all meta-command ids, optionally sorted by command name."""
      obs = self.commands
      if sort:
        obs = [self.getMetaCmd(x['id']) for x in obs]
        obs = [x for x in obs if x]
        obs = sorted(obs,key=lambda x: x['name'])
      ids = [x['id'] for x in obs]
      return ids

    def getMetaCmds(self, context=None, stereotype='', sort=True):
      """
      Return meta-commands filtered by stereotype and optionally executable context.

      When C{context} is provided, role/meta-type/node constraints are evaluated.
      """
      stereotypes = {
        'insert':'manage_add',
        'tab':'manage_tab',
        'repository':'manage_repository',
        'zcatalog':'manage_zcatalog',
        'zmsindex':'manage_zmsindex'}
      metaCmds = []
      portalMasterMetaCmds = None
      for metaCmd in [x for x in self.commands if x['id'].startswith(stereotypes.get(stereotype, ''))]:
        # Acquire from parent.
        if metaCmd.get('acquired', 0)==1:
          if portalMasterMetaCmds is None:
            portalMaster = self.getPortalMaster()
            if portalMaster is not None:
              portalMasterMetaCmds = portalMaster.getMetaCmds(stereotype=stereotype)
          if portalMasterMetaCmds is not None:
            l = [x for x in portalMasterMetaCmds if x['id']==metaCmd['id']]
            if len(l) > 0:
              metaCmd = l[0]
              metaCmd['acquired'] = 1
        else:
          metaCmd = metaCmd.copy()
          metaCmd['home'] = self.aq_parent
          metaCmd['stereotype'] = ' '.join([x for x in stereotypes if metaCmd['id'].startswith(stereotypes[x])])
          metaCmd['action'] = '%smanage_executeMetacmd?id='+metaCmd['id']
          if metaCmd.get('execution') == 2:
            metaCmd['action'] = 'javascript:%%s'+metaCmd['id']
            
        metaCmds.append(metaCmd)
      if context is not None:
        request = context.REQUEST
        auth_user = request['AUTHENTICATED_USER']
        user_roles = context.getUserRoles(auth_user)
        absolute_url = '/'.join(list(context.getPhysicalPath())+[''])
        l = []
        for metaCmd in metaCmds:
          canExecute = True
          if canExecute:
            meta_types = metaCmd.get('meta_types',[])
            hasMetaType = False
            hasMetaType = hasMetaType or '*' in meta_types
            hasMetaType = hasMetaType or context.meta_id in meta_types
            hasMetaType = hasMetaType or 'type(%s)'%context.getType() in meta_types
            canExecute = canExecute and hasMetaType
          if canExecute:
            roles = metaCmd.get('roles',[])
            hasRole = False
            hasRole = hasRole or '*' in roles
            hasRole = hasRole or len(standard.intersection_list(user_roles,roles)) > 0
            hasRole = hasRole or auth_user.has_role('Manager')
            canExecute = canExecute and hasRole
          if canExecute:
            nodes = standard.string_list(metaCmd.get('nodes', '{$}'))
            sl = []
            sl.extend([(context.getHome().id+'/content/'+x[2:-1]+'/').replace('//', '/') for x in [x for x in nodes if x.find('@')<0]])
            sl.extend([(x[2:-1].replace('@', '/content/')+'/').replace('//', '/') for x in [x for x in nodes if x.find('@')>0]])
            hasNode = len([x for x in sl if absolute_url.find(x)>=0]) > 0
            canExecute = canExecute and hasNode
          if canExecute:
            l.append(metaCmd)
        metaCmds = l
      return metaCmds


    @zpublish
    def manage_changeMetacmds(self, btn, lang, REQUEST, RESPONSE):
        """Handle ZMI actions for meta-commands (acquire/save/copy/delete/export/import/insert)."""
        csrfutil.validate_request(REQUEST, operation='meta-command request')
        message = ''
        id = REQUEST.get('id', '')
        
        # Acquire.
        # --------
        if btn == 'BTN_ACQUIRE':
          aq_ids = REQUEST.get('aq_ids', [])
          for newId in aq_ids:
            newAcquired = 1
            self.setMetacmd(None, newId, newAcquired)
          message = self.getZMILangStr('MSG_INSERTED')%str(len(aq_ids))
        
        # Change.
        # -------
        elif btn == 'BTN_SAVE':
          id = REQUEST['id']
          newId = REQUEST['el_id'].strip()
          newAcquired = 0
          newPackage = REQUEST.get('el_package', '').strip()
          newRevision = REQUEST.get('el_revision', '').strip()
          newName = REQUEST.get('el_name', '').strip()
          newTitle = REQUEST.get('el_title', '').strip()
          newMethod = REQUEST.get('el_method')
          newData = REQUEST.get('el_data', '').strip()
          newExecution = REQUEST.get('el_execution', 0)
          newDescription = REQUEST.get('el_description', '').strip()
          newIconClazz = REQUEST.get('el_icon_clazz', '')
          newMetaTypes = REQUEST.get('el_meta_types', [])
          newRoles = REQUEST.get('el_roles', [])
          newNodes = REQUEST.get('el_nodes', '')
          id = self.setMetacmd(id, newId, newAcquired, newPackage, newRevision, newName, \
            newTitle, newMethod, newData, newExecution, newDescription, newIconClazz, \
            newMetaTypes, newRoles, newNodes)
          message = self.getZMILangStr('MSG_CHANGED')
        
        # Copy.
        # -----
        elif btn == 'BTN_COPY':
          metaOb = self.getMetaCmd(id)
          if metaOb.get('acquired', 0) == 1:
            portalMaster = self.getPortalMaster()
            if portalMaster is not None:
              REQUEST.set('ids', [id])
              xml =  portalMaster.manage_changeMetacmds('BTN_EXPORT', lang, REQUEST, RESPONSE)
              self.importXml(xml=xml)
              message = self.getZMILangStr('MSG_IMPORTED')%('<i>%s</i>'%id)
        
        # Delete.
        # -------
        elif btn == 'BTN_DELETE':
          if id:
            ids = [id]
          else:
            ids = REQUEST.get('ids', [])
          for id in ids:
            self.delMetacmd(id)
          id = ''
          message = self.getZMILangStr('MSG_DELETED')%len(ids)
        
        # Export.
        # -------
        elif btn == 'BTN_EXPORT':
          revision = '0.0.0'
          value = []
          ids = REQUEST.get('ids', [])
          for id in self.getMetaCmdIds():
            if id in ids or len(ids) == 0:
              metaCmd = self.getMetaCmd(id)
              revision = metaCmd.get('revision', '0.0.0')
              el_id = metaCmd['id']
              el_package = metaCmd.get('package')
              el_name = metaCmd['name']
              el_title = metaCmd.get('title', '')
              el_meta_type = metaCmd['meta_type']
              el_description = metaCmd['description']
              el_icon_clazz = metaCmd.get('icon_clazz', '')
              el_meta_types = metaCmd['meta_types']
              el_roles = metaCmd['roles']
              el_execution = metaCmd['execution']
              el_data = zopeutil.readObject(metaCmd['home'], metaCmd['id'])
              # Value.
              value.append({'id':el_id,'package':el_package,'revision':revision,'name':el_name,'title':el_title,'description':el_description,'meta_types':el_meta_types,'roles':el_roles,'execution':el_execution,'icon_clazz':el_icon_clazz,'meta_type':el_meta_type,'data':el_data})
          # XML.
          if len(ids)==1:
            filename = '%s-%s.metacmd.xml'%(ids[0], revision)
          else:
            filename = 'export.metacmd.xml'
          content_type = 'text/xml; charset=utf-8'
          export = self.getXmlHeader() + self.toXmlString(value, 1)
          RESPONSE.setHeader('Content-Type', content_type)
          RESPONSE.setHeader('Content-Disposition', 'attachment;filename="%s"'%filename)
          return export
        
        # Import.
        # -------
        elif btn == 'BTN_IMPORT':
          msg_str = ''
          if REQUEST.get('file'):
            f = REQUEST['file']
            filename = f.filename
            self.importXml(xml=f)
            msg_str = filename
          else:
            init = REQUEST['init']
            if isinstance(init, list):
              for filename in init:
                self.importConf(filename)
              msg_str = ', '.join(init)
            else:
              filename = init
              self.importConf(filename)
              msg_str = filename
          message = self.getZMILangStr('MSG_IMPORTED')%('<i>%s</i>'%(msg_str))
        
        # Insert.
        # -------
        elif btn == 'BTN_INSERT':
          newId = REQUEST.get('_id').strip()
          newAcquired = 0
          newPackage = REQUEST.get('_package', '').strip()
          newRevision = REQUEST.get('_revision', '0.0.0').strip()
          newName = REQUEST.get('_name').strip()
          newTitle = REQUEST.get('_title').strip()
          newMethod = REQUEST.get('_type', 'DTML Method')
          newData = None
          newExecution = REQUEST.get('_execution', 0)
          newIconClazz = REQUEST.get('_icon_clazz', '')
          id = self.setMetacmd(None, newId, newAcquired, newPackage, newRevision, newName, newTitle, newMethod, newData, newExecution, newIconClazz=newIconClazz)
          message = self.getZMILangStr('MSG_INSERTED')%id
        
        # Return with message.
        message = standard.url_quote(message)
        return RESPONSE.redirect('manage_main?lang=%s&manage_tabs_message=%s&id=%s'%(lang, message, id))

