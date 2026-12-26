import copy
import gc
import threading
import weakref
import pytest
import unittest.mock as mock

from dominate import util
from dominate.tags import *


def test___get_thread_context(monkeypatch):
    from dominate import dom_tag as sut
    greenlet = mock.Mock()
    greenlet.getcurrent.return_value = 100
    monkeypatch.setattr(sut, 'greenlet', greenlet)

    threading = mock.Mock()
    threading.current_thread.return_value = 200
    monkeypatch.setattr(sut, 'threading', threading)

    assert sut._get_thread_context() is not None

def test_add_raw_string():
    container = div()
    container.add_raw_string('foo')
    assert container.children == ['foo']

def test_clear():
    container = div()
    child = div()
    container.add(child)

    assert container.children == [child]
    assert child.parent == container

    container.clear()

    assert container.children == []
    assert child.parent is None

def test_set_attribute():
    container = div()
    container.add_raw_string('foo')
    container.set_attribute(0, 'bar')

    assert container.children == ['bar']

def test_delete_attribute_child_index():
    container = div('foo', 'bar')

    container.delete_attribute(-1)
    assert container.children == ['foo']

    with pytest.raises(IndexError):
        container.delete_attribute(10)

def test_set_attribute_error():
    container = div()
    with pytest.raises(TypeError, match=(
            'Only integer and string types are valid for assigning '
            'child tags and attributes, respectively.'
        )):
        container.set_attribute(1.0, 'foo')

def test___get_item___child_index_error():
    d = div()
    with pytest.raises(IndexError, match='Child with index "10" does not exist.'):
        d[10]

def test___contains__():
    container = div()
    container.add(div())
    assert 'div' in container

def test_nested_context():
    def sub(*args):
        with div('B') as B:
            B.add(*args)

    with div('A') as A:
        sub(div('C'))

    assert str(A) == \
'''<div>A
  <div>B
    <div>C</div>
  </div>
</div>'''


def test_context_cleared_on_exit():
    with div() as outer:
        child = p('hello')
        sibling = util.lazy(lambda lock: 'ok', threading.Lock())

    assert child._ctx is None
    assert sibling._ctx is None

    outer_ref = weakref.ref(outer)
    sibling_ref = weakref.ref(sibling)
    outer.clear()
    assert copy.deepcopy(child).render() == '<p>hello</p>'

    del outer, sibling
    gc.collect()

    assert outer_ref() is None
    assert sibling_ref() is None


def test_context_cleared_on_exit_with_exception():
    child = None
    with pytest.raises(RuntimeError, match='boom'):
        with div():
            child = p('hello')
            raise RuntimeError('boom')

    assert child._ctx is None


def test_decorator_in_context_does_not_copy_enclosing_frame():
    copies = [0]

    class TrackedTag(div):
        tagname = 'tracked'

        def __deepcopy__(self, memo):
            copies[0] += 1
            memo[id(self)] = self
            return self

    def build():
        with div() as outer:
            TrackedTag()
            util.lazy(lambda lock: 'ok', threading.Lock())

            @div(cls='row')
            def row(x):
                p(x)

            @div(h2('header'), cls='card')
            def card(x):
                p(x)

            row('a')
            row('b')
            card('c')

        assert copies == [0]
        assert outer.render() == (
            '<div>\n'
            '  <tracked></tracked>\n'
            '  ok\n'
            '  <div class="row">\n'
            '    <p>a</p>\n'
            '  </div>\n'
            '  <div class="row">\n'
            '    <p>b</p>\n'
            '  </div>\n'
            '  <div class="card">\n'
            '    <h2>header</h2>\n'
            '    <p>c</p>\n'
            '  </div>\n'
            '</div>'
        )
        return row, card, weakref.ref(outer)

    row, card, outer_ref = build()
    gc.collect()
    assert outer_ref() is None

    outside = card('d')
    assert outside._ctx is None
    assert outside.render() == (
        '<div class="card">\n'
        '  <h2>header</h2>\n'
        '  <p>d</p>\n'
        '</div>'
    )
    assert row('e')._ctx is None
