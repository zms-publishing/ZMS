"""Opt-in browser regressions for a disposable ZMS management instance."""
import os
from pathlib import Path

import pytest


@pytest.fixture
def zmi_page():
    base = os.environ.get('ZMS_UI_TEST_BASE')
    credentials = os.environ.get('ZMS_UI_TEST_CREDENTIALS')
    if not base or not credentials:
        pytest.skip('Set ZMS_UI_TEST_BASE and ZMS_UI_TEST_CREDENTIALS to run UI tests')
    playwright = pytest.importorskip('playwright.sync_api')
    user, password = Path(credentials).read_text().strip().split(':', 1)
    with playwright.sync_playwright() as driver:
        browser = driver.chromium.launch()
        context = browser.new_context(
            viewport={'width': 1280, 'height': 900},
            http_credentials={'username': user, 'password': password, 'send': 'always'},
        )
        page = context.new_page()
        page.goto(base.rstrip('/') + '/metaobj_manager/manage_main?lang=eng')
        page.wait_for_load_state('networkidle')
        yield page
        browser.close()


def open_modal(page):
    page.locator('button.btn-primary[onclick*=insertObj]').first.click()
    page.locator('.modal.show .modal-dialog').wait_for()


@pytest.mark.parametrize('before_open', [True, False])
def test_modal_autocomplete_is_clickable(zmi_page, before_open):
    page = zmi_page
    page.evaluate('''() => document.body.insertAdjacentHTML('beforeend',
        '<div id="ui-test-modal" class="modal" tabindex="-1">' +
        '<div class="modal-dialog"><div class="modal-content">' +
        '<div class="modal-body"></div></div></div></div>')''')
    if not before_open:
        page.evaluate("() => jQuery('#ui-test-modal').modal('show')")
        page.locator('#ui-test-modal.show .modal-dialog').wait_for()
    page.evaluate('''() => {
        const body = document.querySelector('#ui-test-modal .modal-body');
        body.insertAdjacentHTML('beforeend',
            '<div class="col-sm-10"><input id="ui-test-autocomplete" class="form-control"></div>');
        zmiAutocomplete('#ui-test-autocomplete', {lookup: ['apple', 'apricot']});
    }''')
    page.wait_for_function("() => !!jQuery('#ui-test-autocomplete').data('autocomplete')")
    if before_open:
        page.evaluate("() => jQuery('#ui-test-modal').modal('show')")
        page.locator('#ui-test-modal.show .modal-dialog').wait_for()
    page.locator('#ui-test-autocomplete').fill('ap')
    page.locator('.autocomplete-suggestion').first.click()
    assert page.locator('#ui-test-autocomplete').input_value() == 'apple'


@pytest.mark.parametrize('editor', ['ckeditor', 'tinymce'])
def test_modal_editor_dialog_is_clickable(zmi_page, editor):
    page = zmi_page
    open_modal(page)
    page.evaluate('''() => document.querySelector('.modal.show .modal-body')
        .insertAdjacentHTML('beforeend', '<textarea id="ui-test-editor">test</textarea>')''')
    root = Path(__file__).resolve().parents[1] / 'Products/zms/plugins/rte'
    template = (root / editor / 'manage_form.zpt').read_text()
    if editor == 'ckeditor':
        page.add_script_tag(url='/++resource++zms_/ckeditor/ckeditor.js')
        code = template[template.index('function loadCkeditor('):template.index('function zmiRichtextResize(')]
        page.evaluate('(source) => window.eval(source)', code)
        page.evaluate('''() => loadCkeditor('ui-test-editor', {
            customConfig: '', removePlugins: 'scayt,wsc', height: 100,
            on: {instanceReady: () => window.uiTestEditorReady = true}
        })''')
        page.wait_for_function('window.uiTestEditorReady', timeout=20000)
    else:
        page.add_script_tag(url='/++resource++zms_/tinymce/tinymce.min.js')
        setup = template[template.index('setup: function(editor)'):template.index('\n\t\tcontent_css:')]
        setup = setup.rstrip().rstrip(',')
        page.evaluate('''setup => window.eval(
            "tinymce.init({selector:'#ui-test-editor',plugins:'code',height:100," + setup + "})")''', setup)
        page.wait_for_function(
            "() => tinymce.get('ui-test-editor') && tinymce.get('ui-test-editor').initialized",
            timeout=20000,
        )
    bootstrap = page.locator('meta[name=zmi_bootstrap]').get_attribute('content')
    for iteration in range(2):
        if editor == 'ckeditor':
            page.evaluate("() => CKEDITOR.instances['ui-test-editor'].openDialog('link')")
            popup = page.locator('.cke_dialog:has(input)')
            popup.locator('input').first.fill('https://example.com')
            if iteration and bootstrap == '6':
                page.keyboard.press('Escape')
            else:
                page.evaluate('() => CKEDITOR.dialog.getCurrent().hide()')
        else:
            page.evaluate("() => tinymce.get('ui-test-editor').execCommand('mceCodeEditor')")
            popup = page.locator('.mce-window').last
            popup.locator('textarea').first.fill('modified')
            if iteration and bootstrap == '6':
                page.keyboard.press('Escape')
            else:
                page.evaluate("() => tinymce.get('ui-test-editor').windowManager.close()")
        popup.wait_for(state='hidden')
        assert page.locator('.modal.show .modal-dialog').is_visible()


def test_dropdown_keyboard_navigation(zmi_page):
    page = zmi_page
    toggle = page.locator('a.dropdown-toggle').first
    toggle.focus()
    page.keyboard.press('ArrowDown')
    page.locator('.dropdown-menu.show').wait_for()
    page.keyboard.press('ArrowDown')
    assert page.locator('.dropdown-menu.show .dropdown-item:focus').count() == 1
    page.keyboard.press('Escape')
    assert page.locator('.dropdown-menu.show').count() == 0
    assert toggle.evaluate('e => document.activeElement === e')


def test_new_multiselect_items_can_be_reordered(zmi_page):
    page = zmi_page
    page.goto(os.environ['ZMS_UI_TEST_BASE'].rstrip('/') + '/manage_customize?lang=eng')
    page.wait_for_load_state('networkidle')
    page.locator('#Clients-tab').click()
    page.evaluate('''() => {
        const select = document.querySelector('select.zmi-select[multiple]');
        select.innerHTML = '<option value="one">One</option><option value="two">Two</option>';
        select.classList.remove('d-none');
        $ZMI.multiselect(document);
    }''')
    select = page.locator('select.zmi-select[multiple]').first
    container = select.locator('xpath=following-sibling::div[1]')
    for value in ('one', 'two'):
        container.locator('[data-toggle=dropdown]').click()
        container.locator('a.dropdown-item[data-value=' + value + ']').click()
    items = container.locator('.zmi-select.zmi-sortable > .btn')
    page.wait_for_function(
        "() => [...document.querySelectorAll('.zmi-select-container .zmi-sortable > .btn')]"
        ".filter(e => e.getAttribute('draggable') === 'true').length === 2"
    )
    items.last.drag_to(items.first, source_position={'x': 40, 'y': 10}, target_position={'x': 40, 'y': 10})
    assert items.evaluate_all('(elements) => elements.map(e => e.dataset.value)') == ['two', 'one']
    assert set(select.evaluate('(e) => Array.from(e.selectedOptions).map(o => o.value)')) == {'0:two', '1:one'}
