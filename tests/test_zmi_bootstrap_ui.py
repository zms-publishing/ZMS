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


def test_bootstrap6_legacy_modal_keeps_bootstrap4_shell_styles(zmi_page):
    page = zmi_page
    if page.locator('meta[name=zmi_bootstrap]').get_attribute('content') != '6':
        pytest.skip('Requires Bootstrap 6 mode')
    page.evaluate('''() => document.body.insertAdjacentHTML('beforeend',
        '<div id="ui-test-modal" class="modal">' +
        '<div class="modal-dialog"><div class="modal-content">' +
        '<div class="modal-header"><h5 class="modal-title">Title</h5>' +
        '<button class="close" type="button"><span>×</span></button></div>' +
        '<div class="modal-body">Body</div>' +
        '<div class="modal-footer"><button class="btn btn-primary">Save</button></div>' +
        '</div></div></div>')''')
    page.evaluate("() => jQuery('#ui-test-modal').modal('show')")
    dialog = page.locator('#ui-test-modal > dialog.zmi-compat-dialog[open]')
    dialog.wait_for()

    shell = dialog.locator('.modal-content').evaluate('''element => {
        const style = getComputedStyle(element);
        return {
            display: style.display,
            background: style.backgroundColor,
            borderColor: style.borderTopColor,
            radius: style.borderRadius
        };
    }''')
    assert shell == {
        'display': 'flex',
        'background': 'rgb(255, 255, 255)',
        'borderColor': 'rgba(0, 0, 0, 0.2)',
        'radius': '4.8px',
    }

    header = dialog.locator('.modal-header')
    assert header.evaluate('element => getComputedStyle(element).display') == 'flex'
    assert header.evaluate(
        'element => getComputedStyle(element).borderBottomColor'
    ) == 'rgb(222, 226, 230)'
    assert dialog.locator('.modal-body').evaluate(
        'element => getComputedStyle(element).padding'
    ) == '16px'
    assert dialog.locator('.modal-footer').evaluate(
        'element => getComputedStyle(element).display'
    ) == 'flex'


def test_dropdown_keyboard_navigation(zmi_page):
    page = zmi_page
    closed_menu = page.locator('.dropdown-menu:not(.show)').first
    assert closed_menu.count()
    assert not closed_menu.is_visible()
    toggle = page.locator('a.dropdown-toggle').first
    toggle.focus()
    page.keyboard.press('ArrowDown')
    page.locator('.dropdown-menu.show').wait_for()
    page.keyboard.press('ArrowDown')
    assert page.locator('.dropdown-menu.show .dropdown-item:focus').count() == 1
    page.keyboard.press('Escape')
    assert page.locator('.dropdown-menu.show').count() == 0
    assert toggle.evaluate('e => document.activeElement === e')


def test_bootstrap6_property_form_labels_remain_horizontal(zmi_page):
    page = zmi_page
    if page.locator('meta[name=zmi_bootstrap]').get_attribute('content') != '6':
        pytest.skip('Requires Bootstrap 6 mode')
    page.goto(os.environ['ZMS_UI_TEST_BASE'].rstrip('/') + '/manage_properties?lang=eng')
    page.wait_for_load_state('networkidle')
    stylesheets = page.locator('link[rel=stylesheet]').evaluate_all(
        '(elements) => elements.map(element => element.href)'
    )
    assert not any('zmi_base.css' in href for href in stylesheets)
    assert any('zmi.theme.bs4.css' in href for href in stylesheets)
    assert not any('zmi.compat.bs6.css' in href for href in stylesheets)

    row = page.locator('form.form-horizontal .form-group.row').filter(
        has=page.locator('input.form-control')
    ).first
    label = row.locator('label').first.bounding_box()
    control = row.locator('input.form-control').first.bounding_box()
    assert label and control
    assert label['x'] + label['width'] <= control['x']


def test_zmsindex_inline_form_controls_stay_on_one_line(zmi_page):
    page = zmi_page
    if page.locator('meta[name=zmi_bootstrap]').get_attribute('content') != '6':
        pytest.skip('Requires Bootstrap 6 mode')
    page.goto(os.environ['ZMS_UI_TEST_BASE'].rstrip('/') + '/zmsindex/manage_main?lang=ger')
    page.wait_for_load_state('networkidle')

    inline_form = page.locator('#zmsindex .form-inline').first
    assert inline_form.evaluate('element => getComputedStyle(element).display') == 'flex'
    controls = inline_form.evaluate('''element => [...element.children]
        .filter(child => child.matches('.btn-group, .input-group'))
        .map(child => {
            const rect = child.getBoundingClientRect();
            return {x: rect.x, y: rect.y, width: rect.width, height: rect.height};
        })''')
    assert len(controls) == 3
    centers = [control['y'] + control['height'] / 2 for control in controls]
    assert max(centers) - min(centers) < 1
    assert controls[0]['x'] < controls[1]['x'] < controls[2]['x']


def test_bootstrap6_bs4_theme_matches_visual_baseline(zmi_page):
    page = zmi_page
    if page.locator('meta[name=zmi_bootstrap]').get_attribute('content') != '6':
        pytest.skip('Requires Bootstrap 6 mode')
    page.goto(os.environ['ZMS_UI_TEST_BASE'].rstrip('/') + '/manage_properties?lang=ger')
    page.wait_for_load_state('networkidle')

    stylesheets = page.locator('link[rel=stylesheet]').evaluate_all(
        '(elements) => elements.map(element => element.href)'
    )
    theme_index = next(i for i, href in enumerate(stylesheets) if 'zmi.theme.bs4.css' in href)
    core_index = next(i for i, href in enumerate(stylesheets) if 'zmi.core.css' in href)
    assert theme_index < core_index

    theme = page.locator('body').evaluate('''element => {
        const style = getComputedStyle(element);
        return {
            foreground: style.getPropertyValue('--bs-fg-body').trim(),
            border: style.getPropertyValue('--bs-border-color').trim(),
            radius: style.getPropertyValue('--bs-radius-5').trim()
        };
    }''')
    assert theme == {
        'foreground': '#212529',
        'border': '#dee2e6',
        'radius': '0.25rem',
    }

    control = page.locator('.form-control').first
    assert control.evaluate(
        'element => getComputedStyle(element).borderColor'
    ) == 'rgb(206, 212, 218)'
    assert control.evaluate(
        'element => getComputedStyle(element).borderRadius'
    ) == '4px'

    button = page.locator('.btn').first
    assert button.evaluate(
        'element => getComputedStyle(element).getPropertyValue("--bs-btn-gap").trim()'
    ) == '0'
    assert button.evaluate(
        'element => getComputedStyle(element).borderRadius'
    ) == '4px'
    icon_button = page.evaluate('''() => {
        const button = document.createElement('button');
        button.className = 'btn';
        button.style.color = 'rgb(1, 2, 3)';
        button.innerHTML = '<i></i><span>Action</span>';
        document.body.appendChild(button);
        const result = {
            gap: getComputedStyle(button).getPropertyValue('--bs-btn-gap').trim(),
            iconColor: getComputedStyle(button.firstElementChild).color,
            buttonColor: getComputedStyle(button).color
        };
        button.remove();
        return result;
    }''')
    assert icon_button == {
        'gap': '0',
        'iconColor': 'rgb(1, 2, 3)',
        'buttonColor': 'rgb(1, 2, 3)',
    }

    table_border = page.locator('.table').first.evaluate(
        'element => getComputedStyle(element).borderColor'
    )
    assert table_border == 'rgb(222, 226, 230)'

    normal_motion = page.evaluate('''() => {
        const collapse = document.createElement('div');
        collapse.className = 'collapse';
        document.body.appendChild(collapse);
        const style = getComputedStyle(collapse);
        const result = {
            duration: style.getPropertyValue('--bs-transition-collapse-duration').trim(),
            property: style.getPropertyValue('--bs-transition-collapse-property').trim()
        };
        collapse.remove();
        return result;
    }''')
    assert normal_motion == {'duration': '0.35s', 'property': 'block-size'}

    page.emulate_media(reduced_motion='reduce')
    reduced_motion = page.evaluate('''() => {
        const collapse = document.createElement('div');
        collapse.className = 'collapse show';
        document.body.appendChild(collapse);
        const style = getComputedStyle(collapse);
        return {
            transitionDuration: style.transitionDuration,
            animation: style.animationName
        };
    }''')
    assert reduced_motion == {'transitionDuration': '0s', 'animation': 'none'}


def test_bootstrap6_property_tables_and_control_groups_keep_bootstrap4_layout(zmi_page):
    page = zmi_page
    if page.locator('meta[name=zmi_bootstrap]').get_attribute('content') != '6':
        pytest.skip('Requires Bootstrap 6 mode')
    page.goto(os.environ['ZMS_UI_TEST_BASE'].rstrip('/') + '/manage_properties?lang=eng')
    page.wait_for_load_state('networkidle')

    row = page.locator('table tr.form-group').first
    assert row.evaluate('element => getComputedStyle(element).display') == 'table-row'
    cell = row.locator('td.form-group')
    assert cell.evaluate('element => getComputedStyle(element).display') == 'table-cell'
    assert cell.evaluate('element => getComputedStyle(element).paddingLeft') == '12px'
    table_box = row.evaluate('''element => {
        const table = element.closest('table');
        const parent = table.parentElement;
        return {
            table: table.getBoundingClientRect(),
            parent: parent.getBoundingClientRect(),
            parentPadding: getComputedStyle(parent).paddingLeft
        };
    }''')
    assert table_box['parentPadding'] == '0px'
    assert abs(table_box['table']['x'] - table_box['parent']['x']) < 1
    assert abs(table_box['table']['width'] - table_box['parent']['width']) < 1

    input_group = page.locator('.input-group').first
    assert input_group.locator('.input-group-prepend').evaluate(
        'element => getComputedStyle(element).display'
    ) == 'flex'
    assert input_group.locator('.form-control').evaluate(
        'element => getComputedStyle(element).borderRadius'
    ) == '0px 4px 4px 0px'
    assert input_group.locator('.input-group-text').evaluate(
        'element => getComputedStyle(element).borderRadius'
    ) == '4px 0px 0px 4px'

    custom_file = page.locator('.zmi-input-file .custom-file').first
    assert abs(custom_file.bounding_box()['height'] - 35) < 1
    assert abs(
        custom_file.bounding_box()['width']
        - page.locator('.zmi-input-file').first.bounding_box()['width']
    ) < 1
    assert custom_file.locator('.custom-file-input').evaluate(
        'element => getComputedStyle(element).opacity'
    ) == '0'

    button_group = page.locator('.btn-group.align-items-center').first
    assert button_group.evaluate('element => getComputedStyle(element).display') == 'inline-flex'
    buttons = button_group.locator(':scope > .btn')
    assert buttons.nth(0).evaluate(
        'element => getComputedStyle(element).borderRadius'
    ) == '4px 0px 0px 4px'
    assert buttons.nth(1).evaluate(
        'element => getComputedStyle(element).borderRadius'
    ) == '0px 4px 4px 0px'
    assert buttons.nth(0).evaluate('element => getComputedStyle(element).minHeight') == '0px'
    assert abs(page.locator('.form-group.row.activity').bounding_box()['height'] - 35) < 1


def test_bootstrap6_navbar_and_dropdown_match_zms_layout(zmi_page):
    page = zmi_page
    if page.locator('meta[name=zmi_bootstrap]').get_attribute('content') != '6':
        pytest.skip('Requires Bootstrap 6 mode')
    page.goto(os.environ['ZMS_UI_TEST_BASE'].rstrip('/') + '/manage_main?lang=ger')
    page.wait_for_load_state('networkidle')

    stylesheets = page.locator('link[rel=stylesheet]').evaluate_all(
        '(elements) => elements.map(element => element.href)'
    )
    assert any('zmi.theme.bs4.css' in href for href in stylesheets)
    assert not any('zmi_base.css' in href for href in stylesheets)

    assert page.locator('nav#tabs').is_visible()
    assert page.locator('nav#tabs .nav-link').first.evaluate(
        'element => getComputedStyle(element).paddingTop'
    ) == '8px'
    navbar = page.locator('header.navbar')
    assert navbar.count()
    assert navbar.evaluate(
        'element => Math.abs(element.getBoundingClientRect().height - 42.4) < 1'
    )
    nav_items = navbar.locator('ul.navbar-nav')
    assert nav_items.evaluate('element => getComputedStyle(element).paddingLeft') == '0px'
    assert nav_items.evaluate('element => getComputedStyle(element).gap') == '0px'
    assert nav_items.evaluate(
        'element => parseFloat(getComputedStyle(element).marginLeft) > 0'
    )
    assert navbar.evaluate(
        'element => getComputedStyle(element).justifyContent'
    ) == 'space-between'

    toggle = navbar.locator('.dropdown-toggle').first
    assert toggle.evaluate(
        'element => getComputedStyle(element, "::after").content'
    ) == '""'
    toggle.click()
    menu = toggle.locator('xpath=..').locator('.dropdown-menu')
    menu.wait_for()
    assert abs(menu.bounding_box()['x'] - toggle.locator('xpath=..').bounding_box()['x']) < 1
    menu_style = menu.evaluate('''element => {
        const style = getComputedStyle(element);
        return {
            display: style.display,
            position: style.position,
            backgroundColor: style.backgroundColor
        };
    }''')
    assert menu_style == {
        'display': 'block',
        'position': 'absolute',
        'backgroundColor': 'rgb(255, 255, 255)',
    }
    assert menu.locator('.dropdown-item').first.evaluate(
        'element => getComputedStyle(element).display'
    ) == 'block'
    assert menu.locator('.dropdown-item').first.evaluate(
        'element => getComputedStyle(element).textDecoration'
    ) == 'none'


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
