"""
__init__.py - ZMS product initialization module.

This module handles the core initialization of the ZMS (Zope Management System)
product during Zope startup. It is responsible for:
  - Registering ZMS content types (ZMS, ZMSCustom, ZMSSqlDb, ZMSLinkContainer,
    ZMSLinkElement, MediaDb, ZMSAttributeContainer) with the Zope application
    context to make them available for object instantiation.
  - Configuring language resources by parsing the C{_language.yaml} import file
    and automatically generating language-specific JavaScript files
    (C{i18n/<lang>.js}) for client-side internationalization support.
  - Setting up session storage infrastructure by ensuring the existence of
    C{temp_folder} and C{session_data} containers for temporary data storage
    during user sessions.
  - Performing automated minification of static assets (JavaScript and CSS files)
    based on configuration parameters to reduce file sizes and improve
    performance. This includes generation of hash values for cache-busting.
  - Registering language dictionaries and configuration dictionaries in the
    Zope misc container (C{OFS.misc_.misc_.zms}) for global access across
    the application.
  - Monkey-patching C{Products.CMFCore.zcml.registerDirectory()} to support
    directory registration outside of package context, and registering additional
    file extensions (xlsx, xls, doc, docx, ppt, pptx, svg, etc.) for proper
    content type handling.


Note: The module expects configuration files to be present at specific paths
within the package home directory, particularly C{version.txt} and
C{import/_language.yaml}.

License: GNU General Public License v2 or later,
Organization: ZMS Publishing
"""

# Imports.
from App.Common import package_home
from ZPublisher import zpublish, zpublish_marked
import OFS.misc_
import codecs
import os
import re
# Product Imports.
from Products.zms import _confmanager, _fileutil
from Products.zms import _multilangmanager
from Products.zms import _mediadb
from Products.zms import _zmsattributecontainer
from Products.zms import standard
from Products.zms import yamlutil
from Products.zms import zms
from Products.zms import zmscustom
from Products.zms import zmssqldb
from Products.zms import zmslinkcontainer
from Products.zms import zmslinkelement
from Products.zms import ZMSLLMConnector
from Products.zms import coauthor

# Imports (zpublish guard).
import importlib
import inspect
import pkgutil


def _zpublish_guard():
    """Default-deny: mark every public method of every class in this package
    as not publishable via URL (``@zpublish(False)``), unless it carries an
    explicit ``@zpublish`` mark in the source.

    Zope's ``ZPublisher`` historically publishes every method that has a
    docstring. Inverting that default makes newly added methods NOT
    publishable by URL ("secure by default"). Methods that must stay
    callable via URL are explicitly decorated with ``@zpublish`` (or
    ``@zpublish(True)``) at their definition.

    ``__call__`` publishing is checked by ``ZPublisher`` with a default of
    True and stays unaffected; similarly, names beginning with an
    underscore are not URL-addressable and are skipped.
    """
    _pkg_path = (os.path.dirname(os.path.abspath(__file__)),)
    for modinfo in pkgutil.iter_modules(_pkg_path):
        module = importlib.import_module('Products.zms.' + modinfo.name)
        for cls in vars(module).values():
            if not isinstance(cls, type) or cls.__module__ != module.__name__:
                continue
            for name, func in list(vars(cls).items()):
                if name.startswith('_') or not inspect.isfunction(func):
                    continue
                if zpublish_marked(func):
                    # explicit mark in the source wins
                    continue
                zpublish(False)(func)


# Apply the guard implicitly when the package is initialized (after all
# product modules are imported above, so their classes exist).
_zpublish_guard()

#################################################################################################################
# ### Allow additional Python modules in restricted context
# ### Use with:
# ### import pdb; pdb.set_trace()
# 
# from AccessControl import allow_module
# allow_module('pdb')
#################################################################################################################

#################################################################################################################
# FilesystemDirectoryView: Monkey patched Products.CMFCore.zcml
#
# Allow directory registration outside of package context to access arbitrary paths configured in overrides.zcml
# 
# Background: 
# The function Products.CMFCore.zcml.registerDirectory() cuts the registering directory path exactly
# at the length of the overrides.zcml containing package path and uses the remaining right as a 'reg_key'.
# If the registering directory path is outside the package context this will end up in strange substrings 
# of the target path string. The patch normalizes the generation of the uses the 'reg_key' by using the 
# name-attribute as the path root (Line 80).
#################################################################################################################
from Products.CMFCore import zcml
from Products.CMFCore.DirectoryView import _dirreg
from Products.CMFCore.DirectoryView import _generateKey
from Products.CMFCore.DirectoryView import ignore
from os import path

_directory_regs = []

def registerDirectory(_context, name, directory=None, recursive=False,
                      ignore=ignore):
    """ Add a new directory to the registry.
    """
    if directory is None:
        subdir = 'skins/%s' % str(name)
        filepath = path.join(_context.package.__path__[0], 'skins', str(name))
    else:
        # subdir = str(directory[len(_context.package.__path__[0]) + 1:])
        subdir = str(name)
        filepath = str(directory)

    if not os.path.isdir(filepath):
        print(f"Ignore: missing '{filepath}' on registerDirectory for {_context.package.__name__}")
        return

    reg_key = _generateKey(_context.package.__name__, subdir)
    _directory_regs.append(reg_key)

    _context.action(
        discriminator=('registerDirectory', reg_key),
        callable=_dirreg.registerDirectoryByKey,
        args=(filepath, reg_key, int(recursive), ignore),
        )

zcml.registerDirectory = registerDirectory
#################################################################################################################

# Additional Registration of FileExtensions 
# will get obsolete with 
# https://github.com/zopefoundation/Products.CMFCore/pull/130
# https://github.com/zopefoundation/Zope/pull/1146

try:
  from Products.CMFCore.DirectoryView import registerFileExtension
  from Products.CMFCore.FSFile import FSFile
  from Products.CMFCore.FSImage import FSImage
  registerFileExtension('xlsx', FSFile)
  registerFileExtension('xls', FSFile)
  registerFileExtension('doc', FSFile)
  registerFileExtension('docx', FSFile)
  registerFileExtension('ppt', FSFile)
  registerFileExtension('pptx', FSFile)
  registerFileExtension('map', FSFile)
  registerFileExtension('svg', FSImage)
  registerFileExtension('ttf', FSFile)
  registerFileExtension('eot', FSFile)
  registerFileExtension('woff', FSFile)
  registerFileExtension('woff2', FSFile)
  registerFileExtension('mp3', FSFile)
  registerFileExtension('mp4', FSFile)
  registerFileExtension('json', FSFile)
except:
  pass


from AccessControl.Permissions import access_contents_information
from AccessControl.SecurityInfo import ClassSecurityInfo

security = ClassSecurityInfo()

security.declareObjectProtected(access_contents_information)
security.setPermissionDefault(access_contents_information,
                              ('Anonymous', 'Manager'))

from OFS.PropertyManager import PropertyManager

@zpublish(False)
@security.protected(access_contents_information)
def getProperty(self, id, d=None):
    """Get the type of property 'id'.

    Returns None if no such property exists.
    """
    if self.hasProperty(id):
        return getattr(self, id)
    return d

PropertyManager.getProperty = getProperty


################################################################################
# Define the initialize() function.
################################################################################

def initialize(context): 
    """Initialize the product."""
    
    create_session_storage_if_neccessary(context)
    try: 
        """Try to register the product."""
        
        context.registerClass(
            zms.ZMS,
            permission = 'Add ZMSs',
            constructors = ( zms.manage_addZMSForm, zms.manage_addZMS),
            container_filter = zms.containerFilter,
            )
        context.registerClass(
            zmscustom.ZMSCustom,
            permission = 'Add ZMSs',
            constructors = (zmscustom.manage_addZMSCustomForm, zmscustom.manage_addZMSCustom),
            container_filter = zmscustom.containerFilter,
            )
        context.registerClass(
            zmssqldb.ZMSSqlDb,
            permission = 'Add ZMSs',
            constructors = (zmssqldb.manage_addZMSSqlDbForm, zmssqldb.manage_addZMSSqlDb),
            container_filter = zmscustom.containerFilter,
            )
        context.registerClass(
            zmslinkcontainer.ZMSLinkContainer,
            permission = 'Add ZMSs',
            constructors = (zmscustom.manage_addZMSCustomForm, zmscustom.manage_addZMSCustom),
            container_filter = zmscustom.containerFilter,
            )
        context.registerClass(
            zmslinkelement.ZMSLinkElement,
            permission = 'Add ZMSs',
            constructors = (zmscustom.manage_addZMSCustomForm, zmscustom.manage_addZMSCustom),
            container_filter = zmscustom.containerFilter,
            )
        context.registerClass(
            _mediadb.MediaDb,
            permission = 'Add ZMSs',
            constructors = (_mediadb.manage_addMediaDb, _mediadb.manage_addMediaDb),
            container_filter = _mediadb.containerFilter,
            )
        context.registerClass(
            _zmsattributecontainer.ZMSAttributeContainer,
            permission = 'Add ZMSs',
            constructors = (_zmsattributecontainer.manage_addZMSAttributeContainer, _zmsattributecontainer.manage_addZMSAttributeContainer),
            container_filter = _zmsattributecontainer.containerFilter,
            )
        context.registerClass(
            ZMSLLMConnector.ZMSLLMConnector,
            permission = 'Add ZMSs',
            constructors = (ZMSLLMConnector.manage_addZMSLLMConnector, ZMSLLMConnector.manage_addZMSLLMConnector),
            container_filter = ZMSLLMConnector.containerFilter,
            )
        
        # register deprecated classes
        dummy_constructors = (zmscustom.manage_addZMSCustomForm, zmscustom.manage_addZMSCustom,)
        dummy_permission = 'Add ZMSs'
        zms.NoETagAdapter.register()
        
        # automated registration of language-dictionary
        if not hasattr(OFS.misc_.misc_,'zms'):
          OFS.misc_.misc_.zms = {}
        OFS.misc_.misc_.zms['langdict']=_multilangmanager.langdict()
        
        # automated registration of configuration
        confdict = _confmanager.ConfDict.get()
        OFS.misc_.misc_.zms['confdict']=confdict

        # register current ZMS product name
        product_name = 'ZMS'
        try:
            # Try importlib.metadata (Python 3.8+, standard library)
            from importlib.metadata import metadata
            pkg_metadata = metadata('ZMS')
            description = pkg_metadata.get('summary', 'ZMS: Simplified Content Modelling')
            if description and description.startswith('ZMS'):
                product_name = description.split(':')[0].strip()
        except Exception:
            pass
        OFS.misc_.misc_.zms['confdict']['ZMS.product_name'] = product_name

        # register current ZMS version
        OFS.misc_.misc_.zms['confdict']['ZMS.version_txt'] = ''
        with open(_fileutil.getOSPath(package_home(globals())+'/version.txt'),'r') as file:
          version_txt = file.read()
          OFS.misc_.misc_.zms['confdict']['ZMS.version_txt'] = version_txt

        # automated minification
        confkeys = confdict.keys()
        for confkey in [x for x in confkeys if x.startswith('gen.') and x+'.include' in confkeys]:
          gen = confdict.get(confkey+'.include').split(',')
          if gen[0] != '':
            standard.writeStdout(context, "automated minification: %s=%s"%(confkey, str(confdict.get(confkey))))
            fileobj = open(translate_path(confdict.get(confkey)), 'w')
            for key in gen:
              fn = translate_path(confdict.get(key))
              fh = open(fn, 'r')
              fc = fh.read()
              fh.close()
              l0 = len(fc)
              if fn.find('.min.') > 0 or fn.find('-min.') > 0:
                standard.writeStdout(context, "add %s (%i Bytes)"%(fn, l0))
              else:
                # Pack
                fc = minify(fn, fc)
                l1 = len(fc)
                standard.writeStdout(context, "add %s (Packed: %i -> %i Bytes)"%(fn, l0, l1))
              fileobj.write(fc)
            fileobj.close()
            # Finally create hash value of packed file content:
            # a. write it into separate file and
            # b. create a configuration parameter
            min_fileobj = open(fileobj.name, 'r')
            min_fileobj_content = min_fileobj.read()
            min_hash = str(standard.encrypt_password(min_fileobj_content,hex=True))
            min_hash_fileobj = open(fileobj.name + '.hash', 'w')
            min_hash_fileobj.write(min_hash)
            OFS.misc_.misc_.zms['confdict']['js_min.hash'] = min_hash
            standard.writeStdout(context, "add %s" % min_hash_fileobj.name)
            min_hash_fileobj.close()
            min_fileobj.close()

        # create hash value of zmi.js
        zmi_js_fileobj = open(translate_path('/++resource++zms_/zmi.js'), 'r')
        zmi_js_fileobj_content = zmi_js_fileobj.read()
        zmi_js_hash = str(standard.encrypt_password(zmi_js_fileobj_content,hex=True))
        zmi_js_hash_fileobj = open(translate_path('/++resource++zms_/zmi.js.hash'), 'w')
        zmi_js_hash_fileobj.write(zmi_js_hash)
        OFS.misc_.misc_.zms['confdict']['js_zmi.hash'] = zmi_js_hash
        standard.writeStdout(context, "add %s" % zmi_js_hash_fileobj.name)
        zmi_js_hash_fileobj.close()

        # automated generation of language JavaScript
        filename = os.sep.join([package_home(globals())]+['import', '_language.yaml'])
        standard.writeStdout(context, "automated generation of language JavaScript: %s"%filename)
        with codecs.open(filename, mode='r', encoding='utf-8') as fileobj:
          # Hint: The _language.yaml file may contain unquoted values with special 
          # characters that are not valid YAML. To ensure proper parsing, we first 
          # normalize the YAML content by quoting all values before parsing
          normalized_yaml = _multilangmanager.normalize_yaml_values(fileobj.read())
          yaml_data = yamlutil.parse(normalized_yaml)
        if isinstance(yaml_data, str):
          raise ValueError(yaml_data)

        d = {}
        langs = []
        for key, values in yaml_data.items():
          if not isinstance(values, dict):
            continue
          for lang in values.keys():
            if lang not in langs:
              langs.append(lang)
          d[key] = values

        # populate language-strings to i18n-js
        path = os.sep.join([package_home(globals())]+['plugins', 'www', 'i18n'])
        if not os.path.exists(path):
          os.mkdir(path)
        for lang in langs:
          filename = os.sep.join([path, '%s.js'%lang])
          standard.writeStdout(context, "generate: %s"%filename)
          fileobj = codecs.open(filename, mode='w', encoding='utf-8')
          fileobj.write('var zmiLangStr={\'lang\':\'%s\''%lang)
          for k in d.keys():
            v = d[k].get(lang)
            if v is not None:
              v = str(v).replace('\'', '\\\'').replace('\n', '\\n')
              fileobj.write(',\'%s\':\''%k)
              fileobj.write(v)
              fileobj.write('\'')
          fileobj.write('};')
          fileobj.close()
    
    except:
        """If you can't register the product, dump error. 
        
        Zope will sometimes provide you with access to "broken product" and
        a backtrace of what went wrong, but not always; I think that only 
        works for errors caught in your main product module. 
        
        This code provides traceback for anything that happened in 
        registerClass(), assuming you're running Zope in debug mode."""
        
        import sys, traceback
        type, val, tb = sys.exc_info()
        sys.stderr.write(''.join(traceback.format_exception(type, val, tb)))
        del type, val, tb

def getData(cell):
    rc = None
    datas = cell.getElementsByTagName('Data')
    if len(datas) > 0:
        data = datas[0]
        rc = getText(data.childNodes)
    return rc

def getText(nodelist):
    rc = []
    for node in nodelist:
        if node.nodeType == node.TEXT_NODE:
            rc.append(node.data)
    return ''.join(rc)

def minify(fn, fc):
  """
  Pack the content of a JavaScript- or CSS-file: remove comments and
  dispensable whitespace. In JavaScript only code is packed. Literals (strings,
  templates, regular expressions) are kept as they are, because whitespace is
  significant there, e.g. the blank in the selector C{':not(.a) .b'}.
  @param fn: the filename (decides on the rules by its extension)
  @type fn: C{str}
  @param fc: the file content
  @type fc: C{str}
  @return: the packed content
  @rtype: C{str}
  """
  s0 = []
  s1 = []
  s2 = []
  s3 = []
  s4 = None
  if fn.endswith('.js'):
    s0 = [ \
        r'\$ZMI\.writeDebug\((.*?)\);', \
        r'/\*(\!|\*|\s)((.|\n|\r|\t)*?)\*/', \
        r'//( |-|\$)((.|\r|\t)*?)\n', \
      ]
    s1 = ['=', '+', '-', '(', ')', ';', ',', ':', '&', '|']
    s2 = []
    s3 = ['\t', ' ', '{ ', '{', '{\n', '{', ' }', '}', ';}', '}', ',\n', ',', ';\n', ';', '\n ', '\n', '  ', ' ', '\n\n', '\n', '}\n}\n', '}}\n']
    # Remaining comments, strings, templates and regular expressions.
    s4 = r'(' \
      + r'//[^\n]*\n?' \
      + r'|/\*[\s\S]*?\*/' \
      + r"|'(?:\\[\s\S]|[^'\\\n])*'" \
      + r'|"(?:\\[\s\S]|[^"\\\n])*"' \
      + r'|`(?:\\[\s\S]|[^`\\])*`' \
      + r'|(?<=[=(,:!&|?{};\[])[ \t]*/(?![*/])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/[a-z]*' \
      + r')'
  elif fn.endswith('.css'):
    s0 = [ \
        r'/\*((.|\n|\r|\t)*?)\*/', \
      ]
    s1 = ['=', '+', '{', '}', '(', ';', ',', ':']
    s2 = [') ', '}\n']
    s3 = ['\t', ' ', '  ', ' ', '\n\n', '\n', ';}', '}']
  fc = fc.strip()
  for s in s0:
    fc = re.sub(s, '', fc)
  # Every second segment is a literal and remains untouched.
  segs = s4 and re.split(s4, fc) or [fc]
  for i in range(0, len(segs), 2):
    seg = segs[i]
    while True:
      done = False
      for k in s1:
        for sk in [' ', '\n']:
          while seg.find(sk+k)>=0:
            seg=seg.replace(sk+k, k)
            done = True
          while k+sk not in s2 and seg.find(k+sk)>=0:
            seg=seg.replace(k+sk, k)
            done = True
      d = s3
      for j in range(len(d)//2):
        k = d[j*2]
        v = d[j*2+1]
        while seg.find(k) >= 0:
          seg = seg.replace(k, v)
          done = True
      if not done:
        break
    segs[i] = seg
  return ''.join(segs)

def translate_path(s):
  """
  translate path
  """
  ZMS_HOME = package_home(globals())
  if s.startswith('/++resource++zms_/'):
    l = ['plugins', 'www']+s.split('/')[2:]
  return os.sep.join([ZMS_HOME]+l)

def create_session_storage_if_neccessary(context):
  """
  Ensure containers for temporary data.
  """
  from OFS.Folder import Folder
  from Products.Transience.Transience import TransientObjectContainer

  app = context.getApplication()
  if not 'temp_folder' in app:
    try:
      from Products.ZODBMountPoint.MountedObject import manage_addMounts
      manage_addMounts(app, paths=('/temp_folder',))
    except:
      # Adding a 'folder' is a just fallback
      # if a 'mount_point' is not available
      # like usually configured via zope.conf
      temp_folder = Folder('temp_folder')
      app._setObject('temp_folder', temp_folder)
  if not 'session_data' in app.temp_folder:
    container = TransientObjectContainer(
        'session_data',
        title='Session Data Container',
        timeout_mins=20
    )
    app.temp_folder._setObject('session_data', container)
