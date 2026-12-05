"""
_accessmanager.py - Access and permission management for ZMS

Access and permission management module for ZMS (Zope Management System).
This module provides comprehensive user, role, and public-access management 
functionality for ZMS objects and containers, including:
  - User management: user creation, deletion, password updates, and attribute 
    persistence through various user folder backends (LDAP, Pluggable Auth Service, 
    classic Zope User Folders)
  - Role management: definition and synchronization of security roles with 
    permission assignments across object hierarchies
  - Local role assignment: fine-grained access control through local role bindings 
    to specific nodes and users
  - Public access control: management of public/restricted content access with 
    synchronized permission inheritance
  - User import/export: bulk user data operations via XML format with fast 
    pickle-based serialization
  - SSO integration: support for Single Sign-On plugins with credential extraction 
    and user attribute synchronization
  - User invitation system: email-based user notification with role information
  - Access validation: permission checking and ZMI (Zope Management Interface) 
    access enforcement with optional registration flow redirects
  - Configuration migration: versioning and upgrade mechanisms for security schema 
    persistence
The module defines role hierarchies (ZMSAdministrator, ZMSEditor, ZMSAuthor, 
ZMSSubscriber, ZMSUserAdministrator) and provides security object mixins 
(AccessableObject, AccessableContainer, AccessManager) that integrate with Zope's 
acquisition model and ZODB persistence layer.

License: GNU General Public License v2 or later,
Organization: ZMS Publishing
"""

# Imports.
from Products.PageTemplates.PageTemplateFile import PageTemplateFile
from ZPublisher import zpublish
from OFS.userfolder import UserFolder
import copy
import pickle
import re
import sys
import time
import zExceptions
# Product Imports.
from Products.zms import _xmllib
from Products.zms import csrfutil
from Products.zms import standard


def updateVersion(root):
  """
  Migrate persisted security settings to the current configuration schema.

  @param root: Root ZMS object
  """
  if not root.REQUEST.get('_accessmanager_updateVersion', False):
    root.REQUEST.set('_accessmanager_updateVersion', True)
    if root.getConfProperty('ZMS.security.build', 0) == 0:
      root.setConfProperty('ZMS.security.build', 1)
      userDefs = {} 
      def visit(docelmnt):
        d = docelmnt.getConfProperty('ZMS.security.users', {})
        for name in d:
          value = d[name]
          userDef = userDefs.get(name)
          if userDef is None:
            userDef = {'nodes':{}}
            for key in value:
              if key not in userDef:
                userDef[key] = value[key]
          nodes = value.get('nodes', {})
          for nodekey in list(nodes):
            node = docelmnt.getLinkObj(nodekey)
            if node is not None:
              newkey = root.getRefObjPath(node)
              userDef['nodes'][newkey] = nodes[nodekey]
          userDefs[name] = userDef
        docelmnt.delConfProperty('ZMS.security.users')
        for client in docelmnt.getPortalClients():
          visit(client)
      visit(root)
      root.setConfProperty('ZMS.security.users', userDefs)
    # centralize ZMS.security.roles
    if root.getConfProperty('ZMS.security.build', 0) == 1:
      root.setConfProperty('ZMS.security.build', 2)
      roleDefs = {}
      def visit(docelmnt):
        d = docelmnt.getConfProperty('ZMS.security.roles', {})
        for name in d:
          value = d[name]
          roleDef = roleDefs.get(name, {})
          for nodekey in value:
            node = docelmnt.getLinkObj(nodekey)
            if node is not None:
              newkey = root.getRefObjPath(node)
              roleDef[newkey] = value[nodekey]
          roleDefs[name] = roleDef
        docelmnt.delConfProperty('ZMS.security.roles')
        for client in docelmnt.getPortalClients():
          visit(client)
      visit(root)
      root.setConfProperty('ZMS.security.roles', roleDefs)
    # centralize ZMS.security.roles
    if root.getConfProperty('ZMS.security.build', 0) == 2:
      root.setConfProperty('ZMS.security.build', 3)
      d = root.getConfProperty('ZMS.security.roles', {})
      for name in d:
        value = d[name]
        newvalue = {'nodes':{}}
        for nodekey in value:
          node = root.getLinkObj(nodekey)
          if node is not None:
            newvalue['nodes'][nodekey] = {'home_id':node.getHome().id,'roles':value[nodekey].get('roles', [])}
        d[name] = newvalue
      root.setConfProperty('ZMS.security.roles', d)
      d = root.getConfProperty('ZMS.security.users', {})
      for name in d:
        value = d[name]
        nodes = value.get('nodes', {})
        for nodekey in list(nodes):
          node = root.getLinkObj(nodekey)
          if node is not None:
            nodes[nodekey]['home_id'] = node.getHome().id
          else:
           del nodes[nodekey]
      root.setConfProperty('ZMS.security.users', d)
    # View management screens
    if root.getConfProperty('ZMS.security.build', 0) == 3:
      root.setConfProperty('ZMS.security.build', 4)
      root.initRoleDefs()
    # View management screens (ii)
    if root.getConfProperty('ZMS.security.build', 0) == 4:
      root.setConfProperty('ZMS.security.build', 5)
      root.synchronizeRolesAccess()

#
#  User Folder Meta-Types.
user_folder_meta_types = ['LDAPUserFolder', 'User Folder', 'Simple User Folder', 'Pluggable Auth Service']

#
#  Role Definitions.
role_defs = {
   'ZMSAdministrator':['*']
  ,'ZMSEditor':['View management screens', 'Access contents information', 'Add ZMSs', 'Add Documents, Images, and Files', 'Copy or Move', 'Delete objects', 'Manage properties', 'Use Database Methods', 'View', 'ZMS Author']
  ,'ZMSAuthor':['View management screens', 'Access contents information', 'Add ZMSs', 'Copy or Move', 'Delete objects', 'Use Database Methods', 'View', 'ZMS Author']
  ,'ZMSSubscriber':['Access contents information', 'View']
  ,'ZMSUserAdministrator':['View management screens', 'Access contents information', 'View', 'ZMS UserAdministrator']
}

def getUserId(user):
  """
  Normalize a user reference to its user id string.

  @param user: User object, user dict, or user id
  @return: User id
  @rtype: C{str}
  """
  if isinstance(user, dict):
    user = user['name']
  elif user is not None and not isinstance(user,str):
    user = user.getId()
  return user

def updateUserPassword(self, user, password, confirm):
  """
  Update a user's password in the underlying user folder.

  @param self: ZMS context object
  @param user: User descriptor dictionary
  @type user: C{dict}
  @param password: New password
  @type password: C{str}
  @param confirm: Password confirmation
  @type confirm: C{str}
  @return: C{True} if the password was changed
  @rtype: C{bool}
  @raise zExceptions.InternalError: If password and confirmation differ
  """
  if password!='******':
    if password != confirm:
      raise zExceptions.InternalError("Passwort <> Confirm")
    userFldr = user['localUserFldr']
    id = user.get('login_name',user.get('user_id'))
    if userFldr.meta_type == 'User Folder':
      roles = userFldr.getUser(id).getRoles()
      domains = userFldr.getUser(id).getDomains()
      userFldr.userFolderEditUser(id, password, roles, domains)
    elif userFldr.meta_type == 'Pluggable Auth Service' and user['plugin'].meta_type == 'ZODB User Manager':
      user['plugin'].updateUserPassword(id, password)
    return True
  return False

def addRole(self, id):
  """
  Add a role and initialize its security configuration entry.

  @param self: ZMS context object
  @param id: Role id
  @type id: C{str}
  """
  #-- Add local role.
  root = self.getRootElement()
  home = root.getHome()
  if id not in home.valid_roles():
    home._addRole(role=id, REQUEST=self.REQUEST)
  #-- Prepare nodes from config-properties.
  security_roles = root.getConfProperty('ZMS.security.roles', {})
  security_roles[id] = security_roles.get(id, {'nodes':{}})
  root.setConfProperty('ZMS.security.roles', security_roles)

def setLocalRoles(self, id, roles=[]):
  """
  Assign filtered local roles to a user on the current node.

  @param self: ZMS context object
  @param id: User id
  @type id: C{str}
  @param roles: Role ids to assign
  @type roles: C{list}
  """
  filtered_roles = [x for x in roles if x in self.valid_roles()]
  if len(filtered_roles) > 0:
    self.manage_setLocalRoles(id, filtered_roles)
  if self.meta_type == 'ZMS':
    home = self.aq_parent
    setLocalRoles(home, id, roles)

def delLocalRoles(self, id):
  """
  Remove all local roles for a user from the current node.

  @param self: ZMS context object
  @param id: User id
  @type id: C{str}
  """
  self.manage_delLocalRoles(userids=[id])
  if self.meta_type == 'ZMS':
    home = self.aq_parent
    delLocalRoles(home, id)

def deleteUser(self, id):
  """
  Delete a user and all of its local role assignments.

  @param self: ZMS context object
  @param id: User id
  @type id: C{str}
  """
  
  # Delete local roles in node.
  nodes = self.getUserAttr(id, 'nodes', {})
  for node in list(nodes):
    ob = self.getLinkObj(node)
    if ob is not None:
      delLocalRoles(ob, id)
  
  # Delete user from ZMS dictionary.
  self.delUserAttr(id)

class UserFolderIAddUserPluginWrapper(object):
  """Adapter exposing a uniform add/remove-user API for classic user folders."""

  def __init__(self, userFldr):
    """
    Initialize the wrapper.

    @param userFldr: Wrapped user folder
    """
    self.userFldr = userFldr
    self.id = userFldr.id
    self.meta_type = userFldr.meta_type
    self.zmi_icon = getattr(userFldr,'zmi_icon','fas fa-users')

  absolute_url__roles__ = None
  def absolute_url( self):
    """Return the absolute URL of the wrapped user folder."""
    return self.userFldr.absolute_url()
  
  def doAddUser( self, login, password ):
    """
    Add a user through the wrapped user folder.

    @param login: Login name
    @type login: C{str}
    @param password: Password
    @type password: C{str}
    """
    roles =  []
    domains =  []
    self.userFldr.userFolderAddUser(login, password, roles, domains)
  
  def removeUser( self, login):
    """
    Remove a user through the wrapped user folder.

    @param login: Login name
    @type login: C{str}
    """
    self.userFldr.userFolderDelUsers([login])


class AccessableObject(object): 
    """Mixin providing access-control helpers for ZMS objects."""

    def getUsers(self, REQUEST=None):
      """
      Return all users with effective roles and languages on this object.

      @param REQUEST: Optional request object
      @return: Mapping of user ids to access information
      @rtype: C{dict}
      """
      users = {}
      d = self.getSecurityUsers()
      for user in d:
        roles = self.getUserRoles( user, aq_parent=0)
        langs = self.getUserLangs( user, aq_parent=0)
        if len(roles) > 0 and len( langs) > 0:
          users[ user] = {'roles':roles,'langs':langs}
      return users

    def hasAccess(self, REQUEST):
      """
      Check whether the authenticated user can view this object.

      @param REQUEST: Zope request object
      @return: C{True} if access is granted
      @rtype: C{bool}
      """
      auth_user = REQUEST.get('AUTHENTICATED_USER')
      access = auth_user.has_permission( 'View', self) in [ 1, True]
      if not access:
        access = access or self.hasPublicAccess() 
      return access

    def getUserRoles(self, userObj, aq_parent=True, resolve=True):
      """
      Resolve effective user roles for this object.

      @param userObj: User object or identifier
      @param aq_parent: Whether to inspect parent nodes
      @type aq_parent: C{bool}
      @param resolve: Whether to resolve security roles recursively
      @type resolve: C{bool}
      @return: Effective role ids
      @rtype: C{list}
      """
      roles = []
      try:
        roles.extend(list(userObj.getRolesInContext(self)))
        if 'Manager' in roles:
          roles = standard.concat_list(roles, ['ZMSAdministrator', 'ZMSEditor', 'ZMSAuthor', 'ZMSSubscriber', 'ZMSUserAdministrator'])
      except:
        pass
      root = self.getRootElement()
      nodes = self.getUserAttr(userObj, 'nodes', {})
      ob = self
      depth = 0
      while ob is not None:
        if depth > sys.getrecursionlimit():
          raise zExceptions.InternalError("Maximum recursion depth exceeded")
        depth = depth + 1
        nodekey = root.getRefObjPath(ob)
        if nodekey in list(nodes):
          roles = standard.concat_list(roles, nodes[nodekey]['roles'])
          break
        if aq_parent:
          ob = ob.getParentNode()
        else:
          ob = None
      # Resolve security_roles.
      if resolve:
        security_roles = self.getSecurityRoles()
        for id in [x for x in roles if x in security_roles]:
          d = security_roles.get(id, {}).get('nodes', {})
          for v in d.values():
            for role in [x.replace(' ', '') for x in v.get('roles', [])]:
              if role not in roles:
                roles.append( role)
      return roles

    def getUserLangs(self, userObj, aq_parent=1):
      """
      Resolve effective language permissions for a user on this object.

      @param userObj: User object or identifier
      @param aq_parent: Whether to inspect parent nodes
      @type aq_parent: C{bool}
      @return: Allowed language ids
      @rtype: C{list}
      """
      langs = []
      try:
        langs.extend(list(getattr(userObj, 'langs', ['*'])))
      except:
        pass
      root = self.getRootElement()
      nodes = self.getUserAttr(userObj, 'nodes', {})
      ob = self
      depth = 0
      while ob is not None:
        if depth > sys.getrecursionlimit():
          raise zExceptions.InternalError("Maximum recursion depth exceeded")
        depth = depth + 1
        nodekey = root.getRefObjPath(ob)
        if nodekey in list(nodes):
          langs = nodes[nodekey]['langs']
          break
        if aq_parent:
          ob = ob.getParentNode()
        else:
          ob = None
      return langs

    #
    # @see ZMSItem#zmi_page_request
    #
    def zmi_page_request(self, *args, **kwargs):
      """
      Preprocess ZMI page requests and enforce access restrictions.

      @return: Redirect response for registration flows when applicable
      """
      request = self.REQUEST
      RESPONSE = request.RESPONSE
      SESSION = request.SESSION
      auth_user = request['AUTHENTICATED_USER']
      # update user-attrs for sso-plugin
      name = str(auth_user)
      user = self.getValidUserids(search_term=name,exact_match=True)
      if user is not None:
        userFldr = user['localUserFldr']
        if userFldr.meta_type == 'Pluggable Auth Service':
          plugin = user['plugin']
          if plugin.meta_type == 'ZMS PluggableAuthService SSO Plugin':
            creds = plugin.extractCredentials(request)
            d = {'name':'label','email':'email'}
            for x in d:
              name = d[x]
              if x in creds:
                v = creds[x]
                if self.getUserAttr(auth_user,name,v) != v:
                  self.setUserAttr(auth_user,name,v)
      # manage must not be accessible for Anonymous (cave: <UnrestrictedUser>.has_role()==1 )
      if request['URL0'].find('/manage') >= 0:
        user_active = SESSION.get('zmi-user-active',None)
        if user_active is None:
          lower = self.getUserAttr(auth_user,'attrActiveStart','')
          upper = self.getUserAttr(auth_user,'attrActiveEnd','')
          user_active = standard.todayInRange(lower, upper)
          SESSION.set('zmi-user-active',user_active)
        if not user_active or ('Anonymous' in request['AUTHENTICATED_USER'].getRolesInContext(request)):
          import zExceptions
          raise zExceptions.Unauthorized
      # manage may be registrable for Authenticated without permissions
      if not isinstance(auth_user,str) and not auth_user.has_permission('ZMS Author',self):
        standard.writeError(self, "[zmi_page_request]: %s"%str(auth_user))
        register = self.getConfProperty('ZMS.register.href','')
        if len(register) > 0:
          url = standard.url_append_params(register,{'came_from':request['URL0']})
          standard.writeError(self, "[zmi_page_request]: redirect to %s"%str(url))
          RESPONSE.redirect(url, lock=1)
          RESPONSE.setHeader('Expires', 'Sat, 01 Jan 2000 00:00:00 GMT')
          RESPONSE.setHeader('Cache-Control', 'no-cache')
        else:
          import zExceptions
          raise zExceptions.Unauthorized


    ###  Public Access (Subscribers)

    def hasRestrictedAccess(self):
      """Return whether this object is explicitly marked as restricted."""
      restricted = False
      if 'attr_dc_accessrights_restricted' in self.getMetaobjAttrIds(self.meta_id):
        restricted = restricted or self.attr( 'attr_dc_accessrights_restricted') in [ 1, True]
      return restricted

    def hasPublicAccess(self):
      """Return whether public access is effectively allowed for this object."""
      public = True
      if 'attr_dc_accessrights_public' in self.getMetaobjAttrIds(self.meta_id):
        public = public and self.attr( 'attr_dc_accessrights_public') in [ 1, True]
      if not public:
        return public
      nodelist = self.breadcrumbs_obj_path()
      nodelist.reverse()
      for node in nodelist:
        f = getattr(node, 'hasRestrictedAccess', None)
        if f is not None:
          public = public and not f()
          if not public:
            return public
      return public


    def synchronizePublicAccess(self):
      """Synchronize public-access permissions with the current restriction flags."""
      # This is ugly, but necessary since ZMSObject is inherited from 
      # AccessableObject and ZMSContainerObject is inherited from 
      # AccessableContainer!
      restricted = self.hasRestrictedAccess()
      if self is not None and self.meta_type == 'ZMSLinkElement' and self.isEmbedded():
        ob = self.getRefObj()
        if ob is not None:
          for item in ob.breadcrumbs_obj_path():
            restricted = restricted or item.hasRestrictedAccess()
            if restricted: 
              break
      else:
        ob = self
      if isinstance( ob, AccessableContainer):
        if restricted:
          self.revokePublicAccess()
        else:
          self.grantPublicAccess()
      

    ###  Properties

    #
    #  Change user.
    manage_userForm = PageTemplateFile('zpt/ZMS/manage_user', globals())
    @zpublish
    def manage_user(self, btn, lang, REQUEST, RESPONSE):
      """
      Update properties of the currently authenticated user.

      @param btn: Action button id
      @type btn: C{str}
      @param lang: UI language id
      @type lang: C{str}
      @param REQUEST: Zope request object
      @param RESPONSE: Zope response object
      """
      csrfutil.validate_request(REQUEST, operation='user profile request')
      message = ''
      
      # Change.
      # -------
      if btn == 'BTN_SAVE':
        id = getUserId(REQUEST['AUTHENTICATED_USER'])
        user = self.findUser(id)
        password = REQUEST.get('password', '******')
        confirm = REQUEST.get('confirm', '')
        if updateUserPassword(self, user, password, confirm):
          self.setUserAttr(id, 'forceChangePassword', 0)
          message += self.getZMILangStr('ATTR_PASSWORD') + ': '
        self.setUserAttr(user, 'email', REQUEST.get('email', '').strip())
        #-- Assemble message.
        message += self.getZMILangStr('MSG_CHANGED')
      
      # Return with message.
      if RESPONSE:
        message = standard.url_quote(message)
        return RESPONSE.redirect('manage_main?lang=%s&manage_tabs_message=%s'%(lang, message))

################################################################################
# CLASS AccessableContainer
################################################################################

class AccessableContainer(AccessableObject): 
    """Access-control mixin for container-like ZMS objects."""

    def synchronizeRolesAccess(self):
      """Synchronize local role permission settings for this container."""
      standard.writeLog(self, '[synchronizeRolesAccess]')
      root = self.getRootElement()
      l = [(x, [x]) for x in role_defs]
      security_roles = self.getSecurityRoles()
      for id in security_roles:
        self.manage_role(role_to_manage=id, permissions=[])
        d_id = security_roles.get(id, {})
        d = d_id.get('nodes', {})
        for nodekey in d:
          node = root.getLinkObj(nodekey)
          if self.is_child_of(node):
            standard.writeLog(self, '[synchronizeRolesAccess]: security_role=%s, nodekey=%s'%(id, nodekey))
            l.append((id, d[nodekey]['roles']))
      manager_permissions = [x['name'] for x in self.permissionsOfRole('Manager') if x['selected'] == 'SELECTED']
      for i in l:
        standard.writeLog(self, '[synchronizeRolesAccess]: role=%s, role_permissions=%s'%(i[0], str(i[1])))
        permissions = []
        for role in i[1]:
          role_permissions = role_defs.get(role, [])
          if '*' in role_permissions:
            role_permissions = manager_permissions
          permissions = standard.concat_list(permissions, role_permissions)
        standard.writeLog(self, '[synchronizeRolesAccess]: role_to_manage=%s, permissions=%s'%(i[0], str(permissions)))
        self.manage_role(role_to_manage=i[0], permissions=permissions)
      # Grant View permission to Authenticated.
      for i in [['Authenticated',['View']]]:
        role = i[0]
        permissions = i[1]
        role_permissions = [x['name'] for x in self.permissionsOfRole(role) if x['selected'] == 'SELECTED']
        permissions = standard.concat_list(permissions, role_permissions)
        self.manage_role(role_to_manage=role, permissions=permissions)


    def refreshClientAssignments(self):
      """Validate and correct persisted node home_id mappings on root config."""
      standard.writeLog(self, '[refreshClientAssignments]')
      root = self.getRootElement()
      if self != root:
        return root.refreshClientAssignments()

      changes = {'users':0, 'roles':0, 'removed_user_nodes':0, 'removed_role_nodes':0}

      def sync_conf_nodes(conf_key, changed_key, removed_key):
        conf = root.getConfProperty(conf_key, {})
        if not isinstance(conf, dict):
          return
        dirty = False
        for principal_id in conf:
          principal_def = conf.get(principal_id, {})
          if not isinstance(principal_def, dict):
            continue
          nodes = principal_def.get('nodes', {})
          if not isinstance(nodes, dict):
            continue
          for nodekey in list(nodes):
            node = root.getLinkObj(nodekey)
            if node is None:
              del nodes[nodekey]
              changes[removed_key] += 1
              dirty = True
              continue
            node_def = nodes.get(nodekey, {})
            if not isinstance(node_def, dict):
              node_def = {}
              nodes[nodekey] = node_def
            home_id = node.getHome().id
            if node_def.get('home_id') != home_id:
              node_def['home_id'] = home_id
              changes[changed_key] += 1
              dirty = True
        # If any changes were made, update the configuration property.
        if dirty:
          root.setConfProperty(conf_key, conf)

      sync_conf_nodes('ZMS.security.users', 'users', 'removed_user_nodes')
      sync_conf_nodes('ZMS.security.roles', 'roles', 'removed_role_nodes')

      # Return with message.
      if self.REQUEST is not None and self.REQUEST.get('RESPONSE') is not None:
        REQUEST = self.REQUEST
        RESPONSE = REQUEST.get('RESPONSE')
        target = REQUEST.get('manage_target', 'manage_users')
        message = 'Refresh-Log: ' + ', '.join([f"{k}={v}" for k, v in changes.items()])
        target = standard.url_append_params(target, {'lang': REQUEST.get('lang'), 'manage_tabs_message': message })
        return RESPONSE.redirect(target)
      return changes


    def grantPublicAccess(self):
      """Grant anonymous and authenticated public access for this container."""
      standard.writeLog(self, '[grantPublicAccess]')
      self.synchronizeRolesAccess()
      manager_permissions = [x['name'] for x in self.permissionsOfRole('Manager') if x['selected'] == 'SELECTED']
      # activate all acquired permissions
      self.manage_acquiredPermissions(manager_permissions)
      # unset access contents information
      for role_to_manage in ['Anonymous', 'Authenticated']:
        self.manage_role(role_to_manage, permissions=[])

    def revokePublicAccess(self):
      """Revoke public access and restore restricted permission handling."""
      standard.writeLog(self, '[revokePublicAccess]')
      self.synchronizeRolesAccess()
      manager_permissions = [x['name'] for x in self.permissionsOfRole('Manager') if x['selected'] == 'SELECTED']
      # deactivate all acquired permissions
      permissions = [x not in ['View'] for x in manager_permissions]
      self.manage_acquiredPermissions(permissions)
      # set access contents information
      for role_to_manage in ['Anonymous', 'Authenticated']:
        self.manage_role(role_to_manage, permissions=['Access contents information'])


class AccessManager(AccessableContainer): 
    """Main access-management mixin for users, roles, and local permissions."""

    # 
    #  Init Role-Definitions and Permission Settings 
    def initRoleDefs(self): 
      """Initialize built-in role definitions and synchronize public access."""
      
      # Init Roles. 
      manager_permissions = [x['name'] for x in self.permissionsOfRole('Manager') if x['selected'] == 'SELECTED']
      for role in role_defs: 
        role_def = role_defs[role] 
        # Add Local Role. 
        if not role in self.valid_roles(): 
            self._addRole(role) 
        # Set permissions for Local Role. 
        role_permissions = role_defs.get(role, [])
        if '*' in role_permissions:
          role_permissions = manager_permissions
        self.manage_role(role_to_manage=role, permissions=role_permissions) 
      
      # Grant public access. 
      self.synchronizePublicAccess() 

    def getRoleName(self, role):
      """
      Return the localized display name for a role.

      @param role: Role id
      @type role: C{str}
      @return: Localized role name
      @rtype: C{str}
      """
      langKey = 'ROLE_%s'%role.upper()
      langStr = self.getZMILangStr(langKey)
      if langKey == langStr:
        return role
      return langStr

    def getSecurityRoles(self):
      """Return configured security-role definitions relevant for this home context."""
      roleDefs = {}
      root = self.getRootElement()
      d = root.getConfProperty('ZMS.security.roles', {})
      if root == self:
        roleDefs = copy.deepcopy(d)
      else:
        home_id = self.getHome().id
        for name in d:
          value = d[name]
          nodes = value.get('nodes', {})
          nodekeys = [x for x in nodes if nodes[x].get('home_id') == home_id]
          roleDef = {'nodes':{}}
          for key in value:
            if key not in roleDef:
              roleDef[key] = value[key]
          for nodekey in nodekeys:
            roleDef['nodes'][nodekey] = nodes[nodekey]
          roleDefs[name] = roleDef
      return roleDefs

    def getSecurityUsers(self, acquired=False):
      """
      Return configured security-user definitions for this home context.

      @param acquired: Include acquired users from parent homes
      @type acquired: C{bool}
      @return: User definition mapping
      @rtype: C{dict}
      """
      userDefs = {}
      root = self.getRootElement()
      d = root.getConfProperty('ZMS.security.users', {})
      if root == self:
        userDefs = copy.deepcopy(d)
      else:
        home_id = self.getHome().id
        home_ids = list(self.getHome().getPhysicalPath())
        for name in d:
          value = d[name]
          nodes = value.get('nodes', {})
          nodekeys = [x for x in nodes if nodes[x].get('home_id') == home_id]
          if len(nodekeys) > 0 or acquired:
            userDef = {'nodes':{}}
            for key in value:
              if key not in userDef:
                userDef[key] = value[key]
            if acquired:
              userDef['acquired'] = len(nodekeys) == 0
              aq_nodekeys = [x for x in nodes if nodes[x].get('home_id') in home_ids]
              nodekeys.extend(aq_nodekeys)
            for nodekey in nodekeys:
              userDef['nodes'][nodekey] = nodes[nodekey]
            userDefs[name] = userDef
      return userDefs

    def searchUsers(self, search_term=''):
      """
      Search the underlying user folder for matching users.

      @param search_term: Search string
      @type search_term: C{str}
      @return: Matching user ids or logins
      @rtype: C{list}
      """
      users = []
      if search_term:
        userFldr = self.getUserFolder()
        doc_elmnts = userFldr.aq_parent.objectValues(['ZMS'])
        if doc_elmnts:
          if userFldr.meta_type == 'LDAPUserFolder':
            login_attr = self.getConfProperty('LDAPUserFolder.login_attr', userFldr.getProperty('_login_attr'))
            users.extend([x[login_attr] for x in userFldr.findUser(search_param=login_attr, search_term=search_term)])
          elif userFldr.meta_type == 'Pluggable Auth Service':
            users.extend([x['login'] for x in userFldr.searchUsers(login=search_term, id=None, exact_match=True)])
          else:
            users.extend([x for x in userFldr.getUserNames() if x == search_term])
      return users

    #
    #  Return searchable attributes for current user-folder.
    def getSearchableAttrs(self):
      """Return searchable attributes supported by the current user folder."""
      attrs = []
      def traverseUserFolders(context):
        if context.meta_type == 'LDAPUserFolder':
          for schema in context.getLDAPSchema():
            name = schema[0]
            label = schema[1]
            attr = (name,'%s (%s)'%(label,name))
            if attr not in attrs:
              attrs.append(attr)
        elif context.meta_type == 'Pluggable Auth Service':
          name = 'login'
          label = 'Login'
          attr = (name,'%s (%s)'%(label,name))
          if attr not in attrs:
            attrs.append(attr)
        # Traverse tree.
        for childNode in context.objectValues():
          traverseUserFolders(childNode)
      traverseUserFolders(self.getUserFolder())
      attrs = sorted(attrs,key=lambda x:x[1])
      return attrs

    def getValidUserids(self, search_term='', search_term_param=None, without_node_check=True, exact_match=False):
      """
      Query user-folder backends and return normalized user records.

      @param search_term: Search string
      @type search_term: C{str}
      @param search_term_param: Optional backend-specific search attribute
      @type search_term_param: C{str}
      @param without_node_check: Whether to skip local-role checks for simple folders
      @type without_node_check: C{bool}
      @param exact_match: Whether to return a single exact-match record
      @type exact_match: C{bool}
      @return: Normalized user record or table data depending on C{exact_match}
      """
      encoding = self.getConfProperty('LDAPUserFolder.encoding','latin-1')
      local_userFldr = self.getUserFolder()
      columns = None
      records = []
      c = [{'id':'name','name':'Name'}]
      userFldr = self.getUserFolder()
      users = []
      if userFldr.meta_type == 'LDAPUserFolder':
        if search_term != '':
          login_attr = self.getConfProperty('LDAPUserFolder.login_attr',userFldr.getProperty('_login_attr'))
          if exact_match:
            search_param = login_attr
          elif search_term_param:
            search_param = search_term_param
          else:
            search_param = self.getConfProperty('LDAPUserFolder.uid_attr',login_attr)
          users.extend(userFldr.findUser(search_param=search_param,search_term=search_term))
      elif userFldr.meta_type == 'Pluggable Auth Service':
        if search_term and search_term != '':
          login_attr = 'login'
          if exact_match:
            search_param = login_attr
          elif search_term_param:
            search_param = search_term_param
          else:
            search_param = self.getConfProperty('LDAPUserFolder.uid_attr',login_attr)
          kw = {search_param:search_term}
          usersDefs = userFldr.searchUsers(**kw)
          
          if exact_match:
            users.extend([x for x in usersDefs if x['login'] == search_term])
          elif search_param != login_attr:
            users.extend(usersDefs)
            # get local users
            for user in userFldr.searchUsers(login=search_term):
              plugin = getattr(userFldr,user['pluginid'])
              if plugin.meta_type == 'ZODB User Manager':
                users.append(user)
          else:
            secUsers = self.getSecurityUsers()
            secUsers = [{'login':x,'user':secUsers[x]} for x in secUsers]
            secUsers = [{'login':x['login'],'label':x['user'].get('label',x['user'].get('details',{}).get('label',''))} for x in secUsers]
            secUsers = [x for x in secUsers if x['label'].lower().find(search_term.lower())>=0]
            for user in usersDefs:
              plugin = getattr(userFldr,user['pluginid'])
              if plugin.meta_type == 'ZMS PluggableAuthService SSO Plugin':
                secUser = [x for x in secUsers if x['login'] == user['login']]
                if secUser:
                  user['label'] = secUser[0]['label']
                  users.append(user)
              else:
                users.append(user)
      else:
        login_attr = 'name'
        for userName in userFldr.getUserNames():
          if without_node_check or (local_userFldr == userFldr) or self.get_local_roles_for_userid(userName):
            if (exact_match and search_term==userName) or \
              search_term == '' or \
              str(search_term).find(userName) >= 0:
              users.append({'name':userName})
      for user in users:
        login_name = user[login_attr]
        d = {}
        d['localUserFldr'] = userFldr
        d['name'] = login_name
        d['user_id'] = login_name
        d['roles'] = []
        d['domains'] = []
        extras = self.getConfProperty('LDAPUserFolder.extras','pluginid,givenName,sn,ou').split(',')
        luf = None
        plugin = None
        _uid_attr = None
        uid = None
        if userFldr.meta_type == 'LDAPUserFolder':
          luf = userFldr
        elif userFldr.meta_type == 'Pluggable Auth Service':
          pluginid = user['pluginid']
          plugin = getattr(userFldr,pluginid)
          if plugin.meta_type == 'LDAP Multi Plugin':
            for o in plugin.objectValues('LDAPUserFolder'):
              luf = o
              break
        if luf is not None:
          _login_attr = self.getConfProperty('LDAPUserFolder.login_attr',luf.getProperty('_login_attr'))
          if exact_match:
            _uid_attr = luf.getProperty('_uid_attr')
          else:
            _uid_attr = self.getConfProperty('LDAPUserFolder.uid_attr',luf.getProperty('_uid_attr'))
          if _uid_attr != _login_attr:
            uid = user[_uid_attr]
        elif plugin is not None and plugin.meta_type == 'ZODB User Manager':
          _uid_attr = login_attr
          uid = plugin.getUserIdForLogin(login_name)
        if uid is not None:
          d['user_id'] = uid
          if len([x for x in c if x['id'] == 'user_id'])==0:
            c.append({'id':'user_id','name':_uid_attr.capitalize(),'type':'string'})
          c = [x for x in c if x['id'] != _uid_attr]
          extras = [x for x in extras if x != _uid_attr]
        for extra in user:
          if extra == 'pluginid':
            pluginid = user[extra]
            plugin = getattr(userFldr,pluginid)
            d['plugin'] = plugin
            editurl = userFldr.absolute_url()+'/'+user.get('editurl','%s/manage_main'%pluginid)
            container = userFldr.aq_parent
            v = '<a href="%s" title="%s" target="_blank"><i class="%s"></i></a>'%(editurl,'%s.%s (%s)'%(container.id,plugin.title_or_id(),plugin.meta_type),getattr(plugin,'zmi_icon','fas fa-users'))
            t = 'html'
          else:
            v = user[extra]
            t = 'string'
          d[extra] = v
          if extra in extras and len([x for x in c if x['id'] == extra])==0:
            c.append({'id':extra,'name':extra.capitalize(),'type':t})
        if exact_match and user[login_attr].lower() == search_term.lower():
          return d
        records.append(d)
      if exact_match:
        return None
      if columns is None:
        columns = c
      return {'columns':columns,'records':records}


    def findUser(self, name):
      """
      Return the normalized user record for a given user id.

      @param name: User id or login name
      @type name: C{str}
      @return: User record or C{None}
      @rtype: C{dict}
      """
      user = self.getValidUserids(search_term=name,exact_match=True)
      if user is not None:
        userFldr = user['localUserFldr']
        # Change password?
        if userFldr.meta_type == 'User Folder':
          user['password'] = True
        elif userFldr.meta_type == 'Pluggable Auth Service' and user['plugin'].meta_type == 'ZODB User Manager':
          user['password'] = True
        # Details
        user['details'] = []
        if 'user_id' in user:
          key = 'user_id'
          label = 'User Id'
          value = user['user_id']
          user['details'].append({'name':key,'label':label,'value':value})
        # LDAPUserFolder: handle schema
        ldapUserFldr = None
        if userFldr.meta_type == 'LDAPUserFolder':
          ldapUserFldr = userFldr
        elif userFldr.meta_type == 'Pluggable Auth Service' and user['plugin'].meta_type == 'LDAP Multi Plugin':
          ldapUserFldr = getattr(user['plugin'],'acl_users')
        if ldapUserFldr is not None:
          for schema in ldapUserFldr.getLDAPSchema():
            key = schema[0]
            label = schema[1]
            value = user.get(key,'')
            user['details'].append({'name':key,'label':label,'value':value})
        # ZMS PluggableAuthService SSO Plugin: handle dict
        # TODO make this code more generic and remove hard-coded dependency to ZMS PluggableAuthService SSO Plugin
        if userFldr.meta_type == 'Pluggable Auth Service' and user['plugin'].meta_type == 'ZMS PluggableAuthService SSO Plugin':
           user_attr = self.getUserAttr(name)
           if user_attr is not None:
             for id in user_attr:
               if id not in user:
                 key = id
                 label = ' '.join([x.capitalize() for x in key.split('_')])
                 value = user_attr[id]
                 user['details'].append({'name':key,'label':label,'value':value})
        # Skip private (e.g. User ID)
        user['details'] = [x for x in user['details'] if not x['label'].startswith('_')]
      return user


    def setUserAttr(self, user, name, value):
      """
      Persist a user attribute in the central security configuration.

      @param user: User reference
      @param name: Attribute name
      @type name: C{str}
      @param value: Attribute value
      """
      user = getUserId(user)
      root = self.getRootElement()
      d = root.getConfProperty('ZMS.security.users', {})
      i = d.get(user, {})
      if name == 'nodes' and isinstance(value, dict):
        t = {}
        for nodekey in value:
          node = self.getLinkObj(nodekey)
          if node is not None:
            newkey = root.getRefObjPath(node)
            t[newkey] = value[nodekey]
        value = t
      i[name] = value
      d[user] = i.copy()
      root.setConfProperty('ZMS.security.users', d)

    def getUserAttr(self, user, name=None, default=None):
      """
      Retrieve a stored or derived user attribute.

      @param user: User reference
      @param name: Attribute name
      @type name: C{str}
      @param default: Default value if attribute is missing
      @return: Attribute value or full user definition
      """
      user = getUserId(user)
      root = self.getRootElement()
      d = root.getConfProperty('ZMS.security.users', {})
      if name is None:
        v = d.get(user, None)
      else:
        i = d.get(user, {})
        v = i.get(name, default)
        if v is None:
          userObj = self.findUser(user)
          if userObj is not None:
            details = userObj.get('details', [])
            for detail in [x for x in details if x['name'] == name]:
              v = detail.get('value', None)
        if v is None and name == 'email':
          v = self.getUserAttr(user, 'mail')
      return v

    def delUser(self, id):
      """
      Delete a user and all of its configured assignments.

      @param id: User id
      @type id: C{str}
      """
      deleteUser(self, id)

    def delUserAttr(self, user):
      """
      Remove a stored user configuration entry.

      @param user: User reference
      """
      user = getUserId(user)
      root = self.getRootElement()
      d = root.getConfProperty('ZMS.security.users', {})
      try:
        del d[user]
        root.setConfProperty('ZMS.security.users', d)
      except:
        standard.writeError(root, '[delUserAttr]: user=%s not deleted!'%str(user))


    def getUserAdderPlugin(self):
      """Return the plugin responsible for creating and deleting users."""
      userFldr = self.getUserFolder()
      if userFldr.meta_type == 'User Folder':
        return UserFolderIAddUserPluginWrapper(userFldr)
      elif userFldr.meta_type == 'Pluggable Auth Service':
        for plugin_id in userFldr.plugins.getAllPlugins('IUserAdderPlugin')['active']:
          plugin = getattr(userFldr, plugin_id)
          return plugin
      return None


    def getUserFolder(self):
      """Return the active user folder, creating a default one if necessary."""
      root = self.getRootElement()
      updateVersion(root)
      home = root.getHome()
      if 'acl_users' in home.objectIds():
        userFldr = home.acl_users
      else:
        # Create default user-folder.
        userFldr = UserFolder()
        home._setObject(userFldr.id, userFldr)
      return userFldr

    def getUserDefinedRoles(self):
      """Return user-defined roles from both the home object and the current object."""
      return list(self.aq_parent.userdefined_roles())+list(self.userdefined_roles())

    ###  Local Users

    def purgeLocalUsers(self, ob=None, valid_userids=[], invalid_userids=[]):
      """
      Remove stale local user assignments from a subtree.

      @param ob: Start object for traversal
      @param valid_userids: Cache of known valid user ids
      @type valid_userids: C{list}
      @param invalid_userids: Cache of known invalid user ids
      @type invalid_userids: C{list}
      @return: HTML status report
      @rtype: C{str}
      """
      rtn = ""
      if ob is None:
        ob = self
        d = self.getSecurityUsers()
        for userid in d:
          if userid is None:
            self.delUser(userid)
          else:
            nodes = self.getUserAttr(userid, 'nodes', {}) 
            for node in list(nodes):
                target = self.getLinkObj(node)
                if target is None:
                  self.delLocalUser(userid, node)
                  rtn += userid + ": remove " + node + "<br/>"
      root = self.getRootElement()
      for local_role in ob.get_local_roles():
        b = False
        userid = local_role[0]
        userroles = local_role[1]
        if 'Owner' not in userroles:
          if userid not in valid_userids and userid not in invalid_userids:
            user = ob.findUser(userid)
            if user is None:
              invalid_userids.append(userid)
            else:
              valid_userids.append(userid)
          if userid in valid_userids:
            nodes = self.getUserAttr(userid, 'nodes', {})
            ref = root.getRefObjPath(self)
            if len([x for x in nodes if (x==ref) or (x=="{$}" and ob.id=="content") or x=="{$%s}"%ob.id or x.endswith("/%s}"%ob.id)])==0:
              b = True
          elif userid in invalid_userids:
            b = True
        if b:
          rtn += ob.absolute_url()+ " " + userid + ": remove " + str(userroles) + "<br/>"
          delLocalRoles(ob, userid)
      
      # Process subtree.
      for subob in ob.objectValues(list(ob.dGlobalAttrs)):
        rtn += self.purgeLocalUsers(subob, valid_userids, invalid_userids)
      
      return rtn


    def toggleUserActive(self, id):
      """
      Apply or remove local roles depending on the user's active state.

      @param id: User id
      @type id: C{str}
      """
      active = self.getUserAttr(id, 'attrActive', 1)
      attrActiveStart = standard.parseLangFmtDate(self.getUserAttr(id, 'attrActiveStart', None))
      if attrActiveStart is not None:
        dt = DateTime(time.mktime(attrActiveStart))
        active = active and dt.isPast()
      attrActiveEnd = standard.parseLangFmtDate(self.getUserAttr(id, 'attrActiveEnd', None))
      if attrActiveEnd is not None:
        dt = DateTime(time.mktime(attrActiveEnd))
        active = active and (dt.isFuture() or (dt.equalTo(dt.earliestTime()) and dt.latestTime().isFuture()))
      nodes = self.getUserAttr(id, 'nodes', {})
      for node in list(nodes):
        ob = self.getLinkObj(node)
        if ob is not None:
          if active:
            roles = nodes[node].get('roles', [])
            setLocalRoles(ob, id, roles)
          else:
            delLocalRoles(ob, id)


    def setLocalUser(self, id, node, roles, langs):
      """
      Assign a local user definition to a node and set local roles.

      @param id: User id
      @type id: C{str}
      @param node: Node reference path
      @type node: C{str}
      @param roles: Role ids
      @type roles: C{list}
      @param langs: Language ids
      @type langs: C{list}
      """
      
      # Insert node to user-properties.
      root = self.getRootElement()
      nodes = root.getUserAttr(id, 'nodes', {})
      ob = self.getLinkObj(node)
      newkey = root.getRefObjPath(ob)
      nodes[newkey] = {'home_id':ob.getHome().id,'langs':langs,'roles':roles}
      root.setUserAttr(id, 'nodes', nodes)
      roles = list(roles)
      if 'ZMSAdministrator' in roles:
        roles.append('Manager')
      
      # Set local roles in node.
      ob = self.getLinkObj(node)
      if ob is not None:
        setLocalRoles(ob, id, roles)


    def delLocalUser(self, id, node):
      """
      Remove a local user assignment from a node.

      @param id: User id
      @type id: C{str}
      @param node: Node reference path
      @type node: C{str}
      """
      
      # Delete node from user-properties.
      root = self.getRootElement()
      nodes = root.getUserAttr(id, 'nodes', {})
      if node in list(nodes): 
        del nodes[node]
        root.setUserAttr(id, 'nodes', nodes)
      
      # Delete local roles in node.
      ob = root.getLinkObj(node)
      if ob is not None:
        delLocalRoles(ob, id)


    ###  Properties

    # Management Interface.
    manage_users = PageTemplateFile('zpt/ZMS/manage_users', globals())
    manage_users_sitemap = PageTemplateFile('zpt/ZMS/manage_users_sitemap', globals())

    #
    #  Change or delete roles.
    @zpublish
    def manage_roleProperties(self, btn, key, lang, REQUEST, RESPONSE=None):
      """
      Create, update, or delete role definitions and role-node bindings.

      @param btn: Action button id
      @type btn: C{str}
      @param key: Edited object type selector
      @type key: C{str}
      @param lang: UI language id
      @type lang: C{str}
      @param REQUEST: Zope request object
      @param RESPONSE: Optional Zope response object
      """
      csrfutil.validate_request(REQUEST, operation='role management request')
      message = ''
      messagekey = 'manage_tabs_message'
      id = REQUEST.get('id', '')
      
      try:
          # Cancel.
          # -------
          if btn in [ 'BTN_CANCEL', 'BTN_BACK']:
            id = ''
          
          # Insert.
          # -------
          if btn == 'BTN_INSERT':
            if key=='obj':
              id = REQUEST.get('newId').strip()
              addRole(self, id)
              #-- Assemble message.
              message = self.getZMILangStr('MSG_INSERTED')%self.getZMILangStr('ATTR_ROLE')
            elif key=='attr':
              #-- Insert node to config-properties.
              root = self.getRootElement()
              nodekey = REQUEST.get('node')
              node = self.getLinkObj(nodekey)
              roles = REQUEST.get('roles', [])
              if not isinstance(roles, list): roles = [roles]
              security_roles = root.getConfProperty('ZMS.security.roles', {})
              newkey = root.getRefObjPath(node)
              d = security_roles.get(id, {'nodes':{}})
              d['nodes'][newkey] = {'home_id':node.getHome().id,'roles':roles}
              security_roles[id] = d
              root.setConfProperty('ZMS.security.roles', security_roles)
              #-- Set permissions in node.
              node.synchronizeRolesAccess()
              #-- Assemble message.
              message = self.getZMILangStr('MSG_INSERTED')%self.getZMILangStr('ATTR_NODE')
          
          # Delete.
          # -------
          elif btn == 'BTN_DELETE':
            if key=='obj':
              root = self.getRootElement()
              #-- Delete local role.
              for home in [self, self.getHome(), root, root.getHome()]:
                if id in home.valid_roles():
                  home._delRoles(roles=[id], REQUEST=REQUEST)
              #-- Delete nodes from config-properties.
              security_roles = root.getConfProperty('ZMS.security.roles', {})
              if id in security_roles: del security_roles[id]
              root.setConfProperty('ZMS.security.roles', security_roles)
              id = ''
            elif key=='attr':
              root = self.getRootElement()
              security_roles = root.getConfProperty('ZMS.security.roles', {})
              d = security_roles.get(id, {'nodes':{}})
              nodekeys = REQUEST.get('nodekeys', [])
              for nodekey in nodekeys:
                #-- Delete node from config-properties.
                if nodekey in d['nodes']:
                  del d['nodes'][nodekey]
                  security_roles[id] = d
                  root.setConfProperty('ZMS.security.roles', security_roles)
                #-- Set permissions in node.
                node = self.getLinkObj(nodekey)
                if node is not None:
                  node.synchronizeRolesAccess()
            #-- Assemble message.
            message = self.getZMILangStr('MSG_DELETED')%int(1)
      
      except:
        message = standard.writeError(self, "[manage_roleProperties]")
        messagekey = 'manage_tabs_error_message'
      
      # Return with message.
      if RESPONSE:
        target = REQUEST.get( 'manage_target', 'manage_users')
        target = standard.url_append_params( target, { 'lang': lang, messagekey: message, 'id':id})
        return RESPONSE.redirect(target)


    #
    #  Change or delete users.
    @zpublish
    def manage_userProperties(self, btn, key, lang, REQUEST, RESPONSE=None):
      """
      Create, update, delete, import, export, or invite managed users.

      @param btn: Action button id
      @type btn: C{str}
      @param key: Edited object type selector
      @type key: C{str}
      @param lang: UI language id
      @type lang: C{str}
      @param REQUEST: Zope request object
      @param RESPONSE: Optional Zope response object
      """
      csrfutil.validate_request(REQUEST, operation='user management request')
      message = ''
      messagekey = 'manage_tabs_message'
      id = REQUEST.get('id', '')
      
      try:
        # Cancel.
        # -------
        if btn in [ 'BTN_CANCEL', 'BTN_BACK']:
          id = ''
        
        # Add.
        # ----
        if btn == 'BTN_ADD':
          id = REQUEST.get('newId', '')
          newPassword = REQUEST.get('newPassword', '')
          newConfirm = REQUEST.get('newConfirm', '')
          newEmail = REQUEST.get('newEmail', '')
          userAdderPlugin = self.getUserAdderPlugin()
          userAdderPlugin.doAddUser( id, newPassword)
          self.setUserAttr( id, 'email', newEmail)
          #-- Assemble message.
          message = self.getZMILangStr('MSG_INSERTED')%self.getZMILangStr('ATTR_USER')
        
        # Insert.
        # -------
        elif btn == 'BTN_INSERT':
          langs = REQUEST.get('langs', [])
          if not isinstance(langs, list): langs = [langs]
          roles = REQUEST.get('roles', [])
          if not isinstance(roles, list): roles = [roles]
          node = REQUEST.get('node')
          ob = self.getLinkObj(node)
          docElmnt = ob.getRootElement()
          node = docElmnt.getRefObjPath(ob)
          docElmnt.setLocalUser(id, node, roles, langs)
          #-- Assemble message.
          message = self.getZMILangStr('MSG_INSERTED')%self.getZMILangStr('ATTR_NODE')
        
        # Change.
        # -------
        elif btn == 'BTN_SAVE':
          if key=='obj':
            attrActive = self.getUserAttr(id, 'attrActive', 1)
            newAttrActive = REQUEST.get('attrActive', 0)
            user = self.findUser(id)
            if user.get('password')==True:
              password = REQUEST.get('password', '******')
              confirm = REQUEST.get('confirm', '')
              updateUserPassword(self, user, password, confirm)
            self.setUserAttr(id, 'forceChangePassword', REQUEST.get('forceChangePassword', 0))
            self.setUserAttr(id, 'attrActive', newAttrActive)
            self.setUserAttr(id, 'attrActiveStart', standard.parseLangFmtDate(REQUEST.get('attrActiveStart')))
            self.setUserAttr(id, 'attrActiveEnd', standard.parseLangFmtDate(REQUEST.get('attrActiveEnd')))
            for key in ['email','profile','user_id']:
              if key in REQUEST.keys():  
                value = REQUEST.get(key, '').strip()
                self.setUserAttr(id, key, value)
            if attrActive != newAttrActive:
              self.toggleUserActive(id)
          #-- Assemble message.
          message = self.getZMILangStr('MSG_CHANGED')
        
        # Delete.
        # -------
        elif btn in ['delete', 'remove', 'BTN_DELETE']:
          if key=='obj':
            ids = REQUEST.get('ids',[id])
            for id in ids:
              #-- Delete user.
              self.delUser(id)
              #-- Remove user.
              if btn == 'remove':
                userAdderPlugin = self.getUserAdderPlugin()
                userAdderPlugin.removeUser( id)
            id = ''
            #-- Assemble message.
            message = self.getZMILangStr('MSG_DELETED')%len(ids)
          elif key=='attr':
            #-- Delete local user.
            nodekeys = REQUEST.get('nodekeys', [])
            for nodekey in nodekeys:
              try:
                self.delLocalUser(id, nodekey)
              except:
                standard.writeError(self, 'can\'t delLocalUser for nodekey=%s'%nodekey)
            #-- Assemble message.
            message = self.getZMILangStr('MSG_DELETED')%int(len(nodekeys))
        
        # Invite.
        # -------
        elif btn == 'BTN_INVITE':
          email = self.getUserAttr(id, 'email', '')
          nodekeys = REQUEST.get('nodekeys', [])
          if len(email) > 0 and len(nodekeys) > 0:
            # Send notification.
            # ------------------
            #-- Recipient
            mto = {}
            mto['To'] = email
            mto['From'] = self.getConfProperty('ZMSAdministrator.email', '')
            #-- Body
            userObj = self.findUser(id)
            mbody = []
            mbody.append(self.getTitle(REQUEST)+' '+self.getHref2IndexHtml(REQUEST))
            mbody.append('\n')
            mbody.append('\n%s: %s'%(self.getZMILangStr('ATTR_ID'), id))
            mbody.append('\n')
            nodes = self.getUserAttr(id, 'nodes', {})
            security_roles = self.getSecurityRoles()
            for nodekey in list(nodes):
              if nodekey in nodekeys:
                node = nodes[nodekey]
                roles = node.get('roles', [])
                zms_roles = [x for x in roles if x not in security_roles]
                if len(zms_roles) > 0:
                  target = self.getLinkObj(nodekey)
                  if target is not None:
                    mbody.append('\n * '+target.getTitlealt(REQUEST)+' ['+self.getZMILangStr('ATTR_ROLES')+': '+', '.join([self.getRoleName(x) for x in zms_roles])+']: '+target.absolute_url()+'/manage')
                for security_role in [x for x in roles if x in security_roles]:
                  for role_nodekey in security_roles[security_role].get('nodes', {}):
                    target = self.getLinkObj(role_nodekey)
                    if target is not None:
                      mbody.append('\n * '+target.getTitlealt(REQUEST)+' ['+self.getZMILangStr('ATTR_ROLES')+': '+self.getRoleName(security_role)+']: '+target.absolute_url()+'/manage')
            mbody.append('\n')
            mbody.append('\n' + self.getZMILangStr('WITH_BEST_REGARDS').replace('\\n', '\n'))
            if len(self.getZMILangStr('WITH_BEST_REGARDS')) < 32:
                mbody.append('\n-------------------------------')
                mbody.append('\n' + str(REQUEST['AUTHENTICATED_USER']))
                mbody.append('\n-------------------------------')
            mbody = ''.join(mbody)
            #-- Subject
            titlealt = self.getTitlealt(REQUEST)
            titlealt = titlealt.replace('&#8203;', '')
            titlealt = titlealt.replace('&nbsp;', ' ')
            titlealt = titlealt.replace('&zwnj;', '')
            msubject = '%s (%s)'%(titlealt, self.getZMILangStr('INVITATION'))
            #-- Send
            self.sendMail(mto, msubject, mbody, REQUEST)
            #-- Assemble message.
            message = self.getZMILangStr('MSG_CHANGED')
        
        # Export.
        # -------
        elif btn == 'BTN_EXPORT':
          content_type = 'text/xml; charset=utf-8'
          filename = 'userlist.xml'
          RESPONSE.setHeader('Content-Type', content_type)
          RESPONSE.setHeader('Content-Disposition', 'inline;filename="%s"'%filename)
          RESPONSE.setHeader('Cache-Control', 'no-cache')
          RESPONSE.setHeader('Pragma', 'no-cache')
          xml = self.getXmlHeader()
          xml += '<userlist>'
          userDefs = self.getSecurityUsers()
          userNames = list(userDefs)
          max_users = int(self.getConfProperty('ZMS.max_users_export', '0'))
          z = 0
          for userName in userNames:
            z += 1
            if max_users != 0:
              if z > max_users:
                break
            xml += '<user>'
            xml += '<uid>%s</uid>'%standard.html_quote(userName)
            email = self.getUserAttr(userName, 'email')
            if email is not None and email:
              xml += '<email>%s</email>'%standard.html_quote(email)
            nodes = self.getUserAttr(userName, 'nodes', {})
            xml += '<nodelist>'
            for nodekey in list(nodes):
              xml += '<node>'
              xml += '<nodeid>%s</nodeid>'%nodekey
              try:
                xml += '<nodeurl>%s</nodeurl>'%(self.getLinkObj(nodekey).getDeclUrl(REQUEST))
              except:
                xml += '<nodeurl></nodeurl>'
              try:  
                title = re.sub(r'&.*;', '', self.getLinkObj(nodekey).getTitle(REQUEST).strip())
                xml += '<nodetitle><![CDATA[%s]]></nodetitle>'%title
              except:
                xml += '<nodetitle></nodetitle>'
              xml += '<langlist>'
              for langid in nodes.get(nodekey, {}).get('langs', []):
                xml += '<lang>%s</lang>'%standard.html_quote(langid)
              xml += '</langlist>'
              xml += '<rolelist>'
              for roleid in nodes.get(nodekey, {}).get('roles', []):
                xml += '<role>%s</role>'%standard.html_quote(roleid)
              xml += '</rolelist>'
              xml += '</node>'
            xml += '</nodelist>'
            xml += '</user>'
          xml += '</userlist>'
          return xml
        
        # Import.
        # -------
        elif btn == 'BTN_IMPORT':
          f = REQUEST['file']
          filename = f.filename
          dom = _xmllib.parseString(f.read())
          for userElement in dom.getElementsByTagName('user'):
            userName = _xmllib.getText(userElement.getElementsByTagName('uid'))
            email = _xmllib.getText(userElement.getElementsByTagName('email'))
            if email:
              self.setUserAttr( userName, 'email', email)
            for nodeElement in userElement.getElementsByTagName('node'):
              node = _xmllib.getText(nodeElement.getElementsByTagName('nodeid'))
              langs = []
              for langElement in nodeElement.getElementsByTagName('lang'):
                langs.append(_xmllib.getText(langElement))
              roles = []
              for roleElement in nodeElement.getElementsByTagName('role'):
                roles.append(_xmllib.getText(roleElement))
              ob = self.getLinkObj(node)
              try:
                docElmnt = ob.getRootElement()
                node = docElmnt.getRefObjPath(ob)
                docElmnt.setLocalUser(userName, node, roles, langs)
              except:
                standard.writeError(self, 'can\'t setLocalUser nodekey=%s'%userName)
          message = self.getZMILangStr('MSG_IMPORTED')%('<em>%s</em>'%filename)
        
        # Fast-Export
        # -----------
        elif btn == 'fastexport':
          path = '%s/var/fastexport.pkl'%standard.getINSTANCE_HOME()
          data = self.getRootElement().getConfProperty('ZMS.security.users', {})
          output = open(path, 'wb')
          pickle.dump(data, output)
          output.close()
          message = self.getZMILangStr('MSG_EXPORTED')%('<em>%s</em>'%path)
        
        # Fast-Import
        # -----------
        elif btn == 'fastimport':
          path = '%s/var/fastexport.pkl'%standard.getINSTANCE_HOME()
          input = open(path, 'rb')
          data = pickle.load(input)
          input.close()
          self.getRootElement().setConfProperty('ZMS.security.users', data)
          message = self.getZMILangStr('MSG_IMPORTED')%('<em>%s</em>'%path)
      
      except:
        message = standard.writeError(self, "[manage_userProperties]")
        messagekey = 'manage_tabs_error_message'
      
      # Return with message.
      if RESPONSE:
        target = REQUEST.get( 'manage_target', 'manage_users')
        target = standard.url_append_params( target, { 'lang': lang, messagekey: message, 'id':id})
        return RESPONSE.redirect(target)

