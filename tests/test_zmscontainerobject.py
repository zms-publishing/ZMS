# encoding: utf-8

from OFS.Folder import Folder
from unittest.mock import Mock, patch
import sys
import time
import unittest
import zExceptions

# Product imports.
from tests.zms_test_util import *
from Products.zms import mock_http
from Products.zms import zms
from Products.zms.zmsobject import ZMSObject

# /Products/zms> python -m unittest discover -s unit_tests
# /Products/zms> python -m unittest test_zmscontainerobject.ZMSContainerObjectTest
class ZMSContainerObjectTest(ZMSTestCase):

  temp_title = 'temp-test'

  def setUp(self):
    folder = Folder('myzmsx')
    folder.REQUEST = mock_http.MockHTTPRequest({'lang':'eng','preview':'preview','theme':'conf:aquire','minimal_init':1,'content_init':1})
    zmscontext = zms.initZMS(folder, 'content', 'titlealt', 'title', 'eng', 'eng', folder.REQUEST)
    self.context = zmscontext
    print('[setUp] create %s'%self.temp_title)
    self.folder = zmscontext.manage_addZMSCustom('ZMSFolder',{'title':self.temp_title,'titlealt':self.temp_title},zmscontext.REQUEST)

  def test_tree(self):
    context = self.context
    request = context.REQUEST
    
    folder = self.folder
    print('>>>>>>>>>> test tree')
    ta1 = folder.manage_addZMSObject('ZMSTextarea',{'text':'Lorem ipsum dolor'},request)
    doc1 = folder.manage_addZMSObject('ZMSDocument',{'title':'document-1','titlealt':'doc-1'},request)
    ta11 = doc1.manage_addZMSObject('ZMSTextarea',{'text':'Lorem ipsum dolor'},request)
    doc2 = folder.manage_addZMSObject('ZMSDocument',{'title':'document-2','titlealt':'doc-2'},request)
    ta21 = doc2.manage_addZMSObject('ZMSTextarea',{'text':'Lorem ipsum dolor'},request)
    doc3 = folder.manage_addZMSObject('ZMSDocument',{'title':'document-3','titlealt':'doc-3'},request)
    ta31 = doc3.manage_addZMSObject('ZMSTextarea',{'text':'Lorem ipsum dolor'},request)
    self.assertEqual(4,len(folder.getChildNodes(request)))
    self.assertEqual(1,len(folder.getChildNodes(request,context.PAGEELEMENTS)))
    self.assertEqual(3,len(folder.getChildNodes(request,context.PAGES)))
    self.assertEqual(7,len(folder.getTreeNodes(request)))
    
    print('>>>>>>>>>> test zmsindex')
    # FIXME catalog = context.zcatalog_index
    print('inline-link from ta11 (%s) to doc2 (%s)'%(ta11.absolute_url(),doc2.absolute_url()))
    ta11.setObjProperty('text','Lorem <a data-id="{$%s}" href="test.html">ipsum</a> dolor'%doc2.get_uid(),request['lang'])
    href = context.getRelativeUrl(ta11.getHref2IndexHtml(request),doc2.getHref2IndexHtml(request))
    print('inline-link from ta11 to doc2: '+href)
    # FIXME self.assertTrue(ta11.attr('text').find('href="%s"'%href)>0)

  def tearDown(self):
    zmscontext = self.context
    print('[tearDown] remove %s'%self.temp_title)
    zmscontext.manage_delObjects([self.folder.id])


class ExecuteMetaCommandSecurityTest(unittest.TestCase):

  def _execute(self, allowed, command):
    owner = Mock()
    owner.getMetaobjAttr.return_value = None
    owner.getMetaCmds.return_value = [command] if allowed else []
    owner.getMetaCmd.return_value = command if allowed else None
    context = Mock()
    context.getMetaobjAttr.return_value = None
    context.meta_id = 'ZMSDocument'
    request = Mock()
    request.get.return_value = 'eng'

    with patch('Products.zms.zmsobject.zopeutil.getObject') as get_object, \
         patch('Products.zms.zmsobject.zopeutil.callObject') as call_object:
      value = ZMSObject.manage_executeMetacmd(
        owner, 'manage_restricted', request, context=context)

    return owner, context, get_object, call_object, value

  def test_meta_command_rejected_before_resolution_when_not_authorized(self):
    command = {'id': 'manage_restricted', 'execution': 1}
    owner = Mock()
    owner.getMetaCmds.return_value = []
    context = Mock()
    context.getMetaobjAttr.return_value = None
    context.meta_id = 'ZMSDocument'
    request = Mock()
    request.get.return_value = 'eng'

    with patch('Products.zms.zmsobject.zopeutil.getObject') as get_object, \
         patch('Products.zms.zmsobject.zopeutil.callObject') as call_object, \
         self.assertRaises(zExceptions.Unauthorized):
      ZMSObject.manage_executeMetacmd(
        owner, command['id'], request, context=context)

    owner.getMetaCmd.assert_not_called()
    get_object.assert_not_called()
    call_object.assert_not_called()

  def test_meta_command_resolved_and_executed_when_authorized(self):
    command = {'id': 'manage_restricted', 'execution': 1}
    owner, context, get_object, call_object, value = self._execute(True, command)

    owner.getMetaCmds.assert_called_once_with(context=context, sort=False)
    owner.getMetaCmd.assert_called_once_with('manage_restricted')
    call_object.assert_called_once_with(
      get_object.return_value, zmscontext=context)
