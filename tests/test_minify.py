# encoding: utf-8

import unittest
from Products.zms import minify

# /Products/zms> python -m unittest tests.test_minify.MinifyTest
class MinifyTest(unittest.TestCase):

    def test_js_code_is_packed(self):
        src = '/** Doc */\nfunction f( a, b ) {\n\t// add\n\tvar c = a + b;\n\treturn c;\n}\n'
        self.assertEqual('\nfunction f(a,b){var c=a+b;return c}', minify('test.js', src))

    def test_js_string_keeps_blanks(self):
        # The blank after ')' is a descendant combinator: without it the selector
        # matches nothing and the insert-dialog of the ZMI submits itself at once.
        selector = '\'#zmiIframeAddDialog .form-group:not([class*="activity"]) .form-control\''
        src = 'if ( $(%s).length == 0 ) {\n\t$("#addInsertBtn").click();\n}\n' % selector
        packed = minify('test.js', src)
        self.assertIn(selector, packed)
        self.assertEqual('if($(%s).length==0){$("#addInsertBtn").click()}' % selector, packed)
        for literal in ['"a , b ; c : d = e + f - g ( h ) i & j | k"', "'it\\'s  { a }'", "'a\\\n  b'"]:
            self.assertEqual('var s=%s;' % literal, minify('test.js', 'var s = %s;' % literal))

    def test_js_template_keeps_blanks(self):
        css = '`\n\t<style>\n\t\tbody:not(.zmi) .contentEditable:hover > * {\n\t\t\tfont: normal 1rem Arial, sans-serif;\n\t\t}\n\t</style>`'
        self.assertEqual('let css=%s;' % css, minify('test.js', 'let css = %s;' % css))

    def test_js_regexp_and_comment_keep_quotes(self):
        # A quote in a regular expression or in a comment must not start a string,
        # and a remaining comment must still end at its line.
        src = "var a = s.replace( /'/g, \"\\\\'\" ) + ' ( ' + s.split( /[\"']/ ).join( ' : ' );\n//don't pack: 'a ( b'\n( function() { b = ' ) '; } )();\n"
        expected = "var a=s.replace( /'/g,\"\\\\'\")+' ( '+s.split( /[\"']/).join(' : ');//don't pack: 'a ( b'\n(function(){b=' ) '})();"
        self.assertEqual(expected, minify('test.js', src))

    def test_css_is_packed(self):
        src = '/* Doc */\na:not(.b) .c {\n\tcolor: red;\n\tmargin: 0 auto;\n}\n'
        self.assertEqual('\na:not(.b) .c{color:red;margin:0 auto}', minify('test.css', src))
