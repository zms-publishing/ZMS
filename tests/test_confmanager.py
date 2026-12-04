# encoding: utf-8

import unittest
from unittest.mock import Mock, patch

import zExceptions
from OFS import misc_

from Products.zms import csrfutil, mock_http
from Products.zms._confmanager import ConfManager
from Products.zms.ZMSMetacmdProvider import ZMSMetacmdProvider
from Products.zms.ZMSMetadictManager import ZMSMetadictManager
from Products.zms.ZMSMetaobjManager import ZMSMetaobjManager
from Products.zms._multilangmanager import MultiLanguageManager


class ConfigCSRFTest(unittest.TestCase):

    def setUp(self):
        self.manager = object.__new__(ConfManager)
        self.manager.REQUEST = mock_http.MockHTTPRequest()

    def make_request(self, **values):
        data = {
            'REQUEST_METHOD': 'POST',
            'BASE0': 'https://zms.example',
            'HTTP_ORIGIN': 'https://zms.example',
        }
        data.update(values)
        request = mock_http.MockHTTPRequest(data)
        request.form = data.copy()
        token = csrfutil.get_token(request)
        request.set(csrfutil.CSRF_TOKEN_NAME, token)
        request.form[csrfutil.CSRF_TOKEN_NAME] = token
        return request

    def test_token_is_stable_within_session(self):
        request = self.make_request()

        token = csrfutil.get_token(request)

        self.assertEqual(token, request.SESSION.get(csrfutil.CSRF_SESSION_KEY))
        self.assertEqual(token, csrfutil.get_token(request))

    def test_valid_post_is_accepted(self):
        request = self.make_request()

        self.manager._validateCustomizeRequest(request)

    def test_get_is_rejected(self):
        request = self.make_request(REQUEST_METHOD='GET')

        with self.assertRaises(zExceptions.MethodNotAllowed):
            self.manager._validateCustomizeRequest(request)

    def test_missing_token_is_rejected(self):
        request = self.make_request()
        request.set(csrfutil.CSRF_TOKEN_NAME, '')

        with self.assertRaises(zExceptions.Forbidden):
            self.manager._validateCustomizeRequest(request)

    def test_wrong_token_is_rejected(self):
        request = self.make_request()
        request.set(csrfutil.CSRF_TOKEN_NAME, 'wrong-token')

        with self.assertRaises(zExceptions.Forbidden):
            self.manager._validateCustomizeRequest(request)

    def test_cross_origin_post_is_rejected(self):
        request = self.make_request(HTTP_ORIGIN='https://attacker.example')

        with self.assertRaises(zExceptions.Forbidden):
            self.manager._validateCustomizeRequest(request)

    def test_validation_can_be_disabled_by_deployment_config(self):
        request = self.make_request(HTTP_ORIGIN='https://attacker.example')
        request.set(csrfutil.CSRF_TOKEN_NAME, 'wrong-token')

        for value in (False, 'False', '0', 'off'):
            with self.subTest(value=value), patch.object(
                    misc_.misc_, 'zms',
                    {'confdict': {'_ZMS.csrf_validation_enabled': value}},
                    create=True):
                self.manager._validateCustomizeRequest(request)

    def test_disabled_validation_still_requires_post(self):
        request = self.make_request(REQUEST_METHOD='GET')

        with patch.object(
                misc_.misc_, 'zms',
                {'confdict': {'_ZMS.csrf_validation_enabled': 'False'}},
                create=True):
            with self.assertRaises(zExceptions.MethodNotAllowed):
                self.manager._validateCustomizeRequest(request)

    def test_malformed_origin_post_is_rejected(self):
        request = self.make_request(HTTP_ORIGIN='null', BASE0='')

        with self.assertRaises(zExceptions.Forbidden):
            self.manager._validateCustomizeRequest(request)

    def test_same_origin_referer_is_accepted_without_origin(self):
        request = self.make_request(
            HTTP_ORIGIN='',
            HTTP_REFERER='https://zms.example/content/manage_customize?lang=eng')

        self.manager._validateCustomizeRequest(request)

    def test_reusable_helper_accepts_custom_operation(self):
        request = mock_http.MockHTTPRequest({
            'REQUEST_METHOD': 'POST',
            'BASE0': 'https://zms.example',
            'HTTP_ORIGIN': 'https://zms.example',
        })
        token = csrfutil.get_token(request)
        request.set(csrfutil.CSRF_TOKEN_NAME, token)

        csrfutil.validate_request(request, operation='meta-command update')

    def test_token_only_validation_supports_legacy_get_mutation(self):
        request = mock_http.MockHTTPRequest({
            'REQUEST_METHOD': 'GET',
            'BASE0': 'https://zms.example',
            'HTTP_REFERER': 'https://zms.example/content/manage_main',
        })
        token = csrfutil.get_token(request)
        request.set(csrfutil.CSRF_TOKEN_NAME, token)

        csrfutil.validate_token(request, operation='legacy update')

        with self.assertRaises(zExceptions.MethodNotAllowed):
            csrfutil.validate_request(request, operation='legacy update')


class MetacmdCSRFTest(unittest.TestCase):

    def setUp(self):
        self.provider = ZMSMetacmdProvider()

    def make_request(self, **values):
        data = {
            'REQUEST_METHOD': 'POST',
            'BASE0': 'https://zms.example',
            'HTTP_ORIGIN': 'https://zms.example',
        }
        data.update(values)
        request = mock_http.MockHTTPRequest(data)
        request.form = data.copy()
        token = csrfutil.get_token(request)
        request.set(csrfutil.CSRF_TOKEN_NAME, token)
        request.form[csrfutil.CSRF_TOKEN_NAME] = token
        return request

    def test_export_requires_post(self):
        request = self.make_request(REQUEST_METHOD='GET')

        with self.assertRaises(zExceptions.MethodNotAllowed):
            self.provider.manage_changeMetacmds(
                'BTN_EXPORT', 'eng', request, request.RESPONSE)

    def test_export_requires_valid_token(self):
        request = self.make_request()
        request.set(csrfutil.CSRF_TOKEN_NAME, 'wrong-token')

        with self.assertRaises(zExceptions.Forbidden):
            self.provider.manage_changeMetacmds(
                'BTN_EXPORT', 'eng', request, request.RESPONSE)

    def test_valid_export_post_is_accepted(self):
        request = self.make_request(ids=[])
        self.provider.getMetaCmdIds = Mock(return_value=[])
        self.provider.getXmlHeader = Mock(return_value='<xml />')
        self.provider.toXmlString = Mock(return_value='')

        result = self.provider.manage_changeMetacmds(
            'BTN_EXPORT', 'eng', request, request.RESPONSE)

        self.assertEqual('<xml />', result)
        self.assertEqual(
            'attachment;filename="export.metacmd.xml"',
            request.RESPONSE.headers['Content-Disposition'])


class MetamodelCSRFTest(unittest.TestCase):

    def make_request(self, **values):
        data = {
            'REQUEST_METHOD': 'POST',
            'BASE0': 'https://zms.example',
            'HTTP_ORIGIN': 'https://zms.example',
        }
        data.update(values)
        request = mock_http.MockHTTPRequest(data)
        token = csrfutil.get_token(request)
        request.set(csrfutil.CSRF_TOKEN_NAME, token)
        return request

    def test_meta_model_requests_require_post(self):
        manager = ZMSMetaobjManager()
        request = self.make_request(REQUEST_METHOD='GET')

        with self.assertRaises(zExceptions.MethodNotAllowed):
            manager.manage_changeProperties(
                'eng', REQUEST=request, RESPONSE=request.RESPONSE)
        with self.assertRaises(zExceptions.MethodNotAllowed):
            manager.manage_ajaxChangeProperties(
                'ZMS', request, request.RESPONSE)

    def test_meta_model_request_requires_valid_token(self):
        manager = ZMSMetaobjManager()
        request = self.make_request()
        request.set(csrfutil.CSRF_TOKEN_NAME, 'wrong-token')

        with self.assertRaises(zExceptions.Forbidden):
            manager.manage_changeProperties(
                'eng', REQUEST=request, RESPONSE=request.RESPONSE)

    def test_metadata_request_requires_valid_token(self):
        manager = ZMSMetadictManager()
        request = self.make_request()
        request.set(csrfutil.CSRF_TOKEN_NAME, 'wrong-token')

        with self.assertRaises(zExceptions.Forbidden):
            manager.manage_changeMetaProperties(
                'BTN_EXPORT', 'eng', request, request.RESPONSE)


class MultilangCSRFTest(unittest.TestCase):

    def make_request(self):
        request = mock_http.MockHTTPRequest({
            'REQUEST_METHOD': 'POST',
            'BASE0': 'https://zms.example',
            'HTTP_ORIGIN': 'https://zms.example',
        })
        token = csrfutil.get_token(request)
        request.set(csrfutil.CSRF_TOKEN_NAME, token + '-invalid')
        return request

    def test_language_requests_require_valid_token(self):
        manager = MultiLanguageManager()
        request = self.make_request()

        with self.assertRaises(zExceptions.Forbidden):
            manager.manage_changeLanguages(
                'eng', 'BTN_DELETE', request, request.RESPONSE)
        with self.assertRaises(zExceptions.Forbidden):
            manager.manage_changeLangDictProperties(
                'eng', 'BTN_DELETE', request, request.RESPONSE)


class DeploymentConfigTest(unittest.TestCase):

    def setUp(self):
        self.manager = object.__new__(ConfManager)
        self.manager.getConfProperties = Mock(
            return_value={'_ZMS.localfs_read': '/zodb/path'})

    def test_deployment_property_ignores_zodb_value(self):
        with patch.object(
                misc_.misc_, 'zms',
                {'confdict': {'_ZMS.localfs_read': '/instance/path'}},
                create=True):
            value = self.manager.getConfProperty('_ZMS.localfs_read', '')

        self.assertEqual('/instance/path', value)

    def test_missing_deployment_property_does_not_fall_back_to_zodb(self):
        with patch.object(misc_.misc_, 'zms', {'confdict': {}}, create=True):
            value = self.manager.getConfProperty('_ZMS.localfs_read', '')

        self.assertEqual('', value)

    def test_deployment_property_cannot_be_persisted_or_deleted(self):
        with self.assertRaises(zExceptions.Forbidden):
            self.manager.setConfProperty('_ZMS.localfs_read', '/new/path')
        with self.assertRaises(zExceptions.Forbidden):
            self.manager.delConfProperty('_ZMS.localfs_read')

        self.assertNotIn('__attr_conf_dict__', self.manager.__dict__)

    def test_regular_property_remains_mutable(self):
        self.manager.setConfProperty('ZMS.localfs_read', '/legacy/path')

        self.assertEqual(
            '/legacy/path',
            self.manager.__attr_conf_dict__['ZMS.localfs_read'])

    @patch('Products.zms._confmanager.ConfDict.get')
    def test_deployment_properties_are_exclusively_read_from_zms_conf(
            self, get_confdict):
        get_confdict.return_value = {
            'last_modified': 123,
            'ZMS.mode.debug': '0',
            '_ZMS.localfs_read': '/instance/path',
            '_opensearch.url': 'http://127.0.0.1:9200',
        }

        properties = self.manager.getDeploymentConfProperties()

        self.assertEqual({
            '_ZMS.localfs_read': '/instance/path',
            '_opensearch.url': 'http://127.0.0.1:9200',
        }, properties)
