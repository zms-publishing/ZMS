# encoding: utf-8

import unittest

import zExceptions

from Products.zms import mock_http
from Products.zms._confmanager import (
    CONFIG_CSRF_SESSION_KEY,
    CONFIG_CSRF_TOKEN_NAME,
    ConfManager,
)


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
        token = ConfManager.getConfigCSRFToken(self.manager, request)
        request.set(CONFIG_CSRF_TOKEN_NAME, token)
        request.form[CONFIG_CSRF_TOKEN_NAME] = token
        return request

    def test_token_is_stable_within_session(self):
        request = self.make_request()

        token = ConfManager.getConfigCSRFToken(self.manager, request)

        self.assertEqual(token, request.SESSION.get(CONFIG_CSRF_SESSION_KEY))
        self.assertEqual(token, ConfManager.getConfigCSRFToken(self.manager, request))

    def test_valid_post_is_accepted(self):
        request = self.make_request()

        self.manager._validateCustomizeRequest(request)

    def test_get_is_rejected(self):
        request = self.make_request(REQUEST_METHOD='GET')

        with self.assertRaises(zExceptions.MethodNotAllowed):
            self.manager._validateCustomizeRequest(request)

    def test_missing_token_is_rejected(self):
        request = self.make_request()
        request.set(CONFIG_CSRF_TOKEN_NAME, '')

        with self.assertRaises(zExceptions.Forbidden):
            self.manager._validateCustomizeRequest(request)

    def test_wrong_token_is_rejected(self):
        request = self.make_request()
        request.set(CONFIG_CSRF_TOKEN_NAME, 'wrong-token')

        with self.assertRaises(zExceptions.Forbidden):
            self.manager._validateCustomizeRequest(request)

    def test_cross_origin_post_is_rejected(self):
        request = self.make_request(HTTP_ORIGIN='https://attacker.example')

        with self.assertRaises(zExceptions.Forbidden):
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
