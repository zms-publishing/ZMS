#!/usr/bin/env python
"""Build zmi.compat.bs4.css from the stylesheets which Zope ships.

The ZMS GUI and content-models use Bootstrap 4 class names. With Bootstrap 6
the generated stylesheet

1. reverts all Bootstrap 6 rules which only refer to class names that exist in
   both versions, and
2. applies the Bootstrap 4 rules instead.

Bootstrap 6 classes (.menu, .dialog, ...) keep their styles. Tooltips, popovers
and the modal positioning are left to Bootstrap 6, whose JavaScript needs them.

Run it again after Zope has updated Bootstrap:

    python scripts/build_bootstrap_compat_css.py
"""
import pathlib
import re

import zmi.styles


RESOURCES = pathlib.Path(zmi.styles.__file__).parent / 'resources'
TARGET = (pathlib.Path(__file__).resolve().parent.parent /
          'Products/zms/plugins/www/bootstrap/zmi.compat.bs4.css')

EXCLUDE = re.compile(
    r'\.(bs-tooltip|tooltip|bs-popover|popover|carousel|toast|'
    r'modal-dialog|modal-backdrop|modal-open|modal-sm|modal-lg|modal-xl)'
    r'|\.modal(?![-\w])')
# Classes which only describe a state
STATES = {'show', 'active', 'disabled', 'focus', 'collapsing', 'was-validated'}
# all:revert would also discard HTML attributes like <col width="64">
HINTS = 'col,[width],[height],[align],[valign],[bgcolor]'


def parse(css):
    """Return a tree of (selector or at-rule, declarations or child nodes)."""
    stack, buf = [[]], ''
    heads = []
    for token in re.findall(r'[^{}]+|[{}]', css):
        if token == '{':
            declarations, _, head = buf.rpartition(';')
            if declarations.strip() and heads:
                stack[-1].append((None, declarations.strip()))
            heads.append(head.strip())
            stack.append([])
            buf = ''
        elif token == '}':
            head, children = heads.pop(), stack.pop()
            if not children:
                stack[-1].append((head, buf.strip()))
            else:
                if buf.strip():
                    children.append((None, buf.strip()))
                stack[-1].append((head, children))
            buf = ''
        else:
            buf += token
    return stack[0]


def load(name):
    css = (RESOURCES / name / 'bootstrap.min.css').read_text(encoding='utf-8')
    return parse(re.sub(r'/\*.*?\*/|@charset[^;]*;', '', css, flags=re.S))


def split(selectors):
    """Split a selector list at the commas outside of parentheses."""
    result, depth, current = [], 0, ''
    for char in selectors:
        depth += {'(': 1, ')': -1}.get(char, 0)
        if char == ',' and not depth:
            result.append(current)
            current = ''
        else:
            current += char
    return result + [current]


def classes(selector):
    return set(re.findall(r'\.([a-zA-Z_][\w-]*)', selector))


def selectors(nodes, parent=''):
    """All selectors of a tree, with nested selectors resolved."""
    for head, body in nodes:
        if head is None or head.startswith(('@keyframes', '@property')):
            continue
        if head.startswith('@'):
            if isinstance(body, list):
                yield from selectors(body, parent)
            continue
        for selector in split(head):
            if parent:
                selector = (selector.replace('&', parent) if '&' in selector
                            else '%s %s' % (parent, selector))
            yield selector
            if isinstance(body, list):
                yield from selectors(body, selector)


def bootstrap4(nodes):
    """The Bootstrap 4 rules without the excluded components."""
    result = []
    for head, body in nodes:
        if head.startswith('@keyframes'):
            result.append('%s{%s}' % (head, ''.join(
                '%s{%s}' % node for node in body)))
        elif head.startswith('@'):
            children = bootstrap4(body) if isinstance(body, list) else []
            if children:
                result.append('%s {\n%s\n}' % (head, '\n'.join(children)))
        else:
            keep = [x for x in split(head) if not EXCLUDE.search(x)]
            if keep:
                result.append('%s{%s}' % (','.join(keep), body))
    return result


def reverts(nodes6, shared):
    """Zero-specificity selectors for the Bootstrap 6 rules to be reverted."""
    elements, pseudo = [], {}
    for selector in selectors(nodes6):
        names = classes(selector)
        if not names & shared or names - shared - STATES:
            continue
        match = re.match(r'(.*?)(::[\w-]+(?:\([^)]*\))?)?$', selector.strip())
        base, element = match.group(1), match.group(2)
        if base.endswith((' ', '>', '+', '~')) or not base:
            base += '*'
        if element:
            pseudo.setdefault(element, []).append(base)
        else:
            elements.append(base)
    result = [':where(%s):where(:not(%s)){all:revert}' % (
        ',\n'.join(sorted(set(elements))), HINTS)]
    for element, bases in sorted(pseudo.items()):
        result.append(':where(%s)%s{all:revert}' % (
            ',\n'.join(sorted(set(bases))), element))
    return result


def build():
    nodes4, nodes6 = load('bootstrap-4.6.0'), load('bootstrap-6.0.0')
    names4 = set().union(*(classes(x) for x in selectors(nodes4)
                           if not EXCLUDE.search(x)))
    names6 = set().union(*(classes(x) for x in selectors(nodes6)))
    shared = (names4 & names6) - STATES
    header = (
        '/*!\n'
        ' * Generated by scripts/build_bootstrap_compat_css.py - do not edit.\n'
        ' * Contains rules of Bootstrap v4.6.0 (https://getbootstrap.com/)\n'
        ' * Copyright 2011-2021 The Bootstrap Authors and Twitter, Inc.\n'
        ' * Licensed under MIT\n'
        ' */\n')
    rules = reverts(nodes6, shared) + bootstrap4(nodes4)
    TARGET.write_text(header + '\n'.join(rules) + '\n', encoding='utf-8')
    print('%s: %i shared classes, %i bytes' % (
        TARGET.name, len(shared), TARGET.stat().st_size))


if __name__ == '__main__':
    build()
