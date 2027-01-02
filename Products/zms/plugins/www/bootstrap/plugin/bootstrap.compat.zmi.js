/**
 * Bootstrap 6 compatibility layer.
 *
 * Bootstrap 6 ships ES modules only and has no jQuery support. This provides the
 * Bootstrap 4 jQuery API ($.fn.modal, .tooltip, .popover, .tab, .collapse),
 * jQuery events (e.g. shown.bs.modal, shown.bs.dropdown) and data-attributes
 * (data-toggle="tab", ...) on top of it, and Bootstrap 4 dropdowns, so that
 * ZMS and content-models work with both versions. Inactive with Bootstrap 4.
 */
(function($) {
	var meta = document.querySelector('meta[name="zmi_bootstrap"]');
	var script = document.querySelector('script[type="module"][src*="bootstrap"]');
	if (!$ || !meta || meta.content != '6' || !script) {
		return;
	}

	// The same URL as the script tag yields the same module instance.
	var bs = null;
	var queue = [];
	import(script.src).then(function(module) {
		bs = module;
		queue.splice(0).forEach(function(fn) { fn(); });
	});

	function plugin(name, invoke) {
		$.fn[name] = function(arg) {
			return this.each(function() {
				var el = this;
				var run = function() { invoke(el, arg); };
				bs ? run() : queue.push(run);
			});
		};
	}

	function call(instance, method) {
		if (typeof method == 'string' && typeof instance[method] == 'function') {
			instance[method]();
		}
	}

	// Bootstrap 4 data-attributes (data-placement, ...) and JS options
	function options(el, arg) {
		var result = {};
		['animation', 'container', 'content', 'delay', 'html', 'placement', 'title', 'trigger'].forEach(function(key) {
			var value = el.getAttribute('data-' + key);
			if (value !== null) {
				if (value === 'true' || value === 'false') {
					value = value === 'true';
				} else if (key === 'delay' && !isNaN(value)) {
					value = Number(value);
				}
				result[key] = value;
			}
		});
		return $.extend(result, typeof arg == 'object' ? arg : {});
	}

	['Tooltip', 'Popover'].forEach(function(name) {
		plugin(name.toLowerCase(), function(el, arg) {
			var method = arg === 'destroy' ? 'dispose' : arg;
			var instance = bs[name].getInstance(el);
			if (!instance) {
				if (method === 'hide' || method === 'dispose') {
					return;
				}
				instance = new bs[name](el, options(el, arg));
			}
			call(instance, method);
		});
	});

	plugin('tab', function(el, arg) {
		if (el.hasAttribute('data-target')) {
			el.setAttribute('data-bs-target', el.getAttribute('data-target'));
		}
		call(bs.Tab.getOrCreateInstance(el), arg);
	});

	plugin('collapse', function(el, arg) {
		var config = {toggle: false};
		if (el.getAttribute('data-parent')) {
			config.parent = el.getAttribute('data-parent');
		}
		var instance = bs.Collapse.getInstance(el);
		// As Bootstrap 4: without method only a new instance is toggled.
		var method = typeof arg == 'string' ? arg : (instance || (arg && arg.toggle === false) ? null : 'toggle');
		call(instance || new bs.Collapse(el, config), method);
	});

	// Bootstrap 6 dialogs must be native <dialog>-elements: replace the inner
	// .modal-dialog and keep .modal, to which code and event handlers refer.
	function toDialog(el) {
		var $el = $(el);
		var $dialog = $el.children('dialog.zmi-compat-dialog');
		if ($dialog.length) {
			return $dialog[0];
		}
		var $old = $el.children('.modal-dialog');
		if (!$old.length) {
			return null;
		}
		var dialog = document.createElement('dialog');
		$.each($old[0].attributes, function(i, attr) {
			dialog.setAttribute(attr.name, attr.value);
		});
		$(dialog).removeAttr('role').addClass('dialog dialog-scrollable zmi-compat-dialog');
		$(dialog).attr('tabindex', -1);
		while ($old[0].firstChild) {
			dialog.appendChild($old[0].firstChild);
		}
		$old.replaceWith(dialog);
		$el.removeClass('fade').removeAttr('aria-hidden tabindex role');
		return dialog;
	}

	$.fn.modal = function(arg) {
		return this.each(function() {
			var el = this;
			var dialog = toDialog(el);
			if (!dialog) {
				return;
			}
			var run = function() {
				var config = {};
				var backdrop = arg && arg.backdrop !== undefined ? arg.backdrop : el.getAttribute('data-backdrop');
				var keyboard = arg && arg.keyboard !== undefined ? arg.keyboard : el.getAttribute('data-keyboard');
				if (backdrop !== null) {
					config.backdrop = backdrop === 'static' ? 'static' : String(backdrop) !== 'false';
				}
				if (keyboard !== null) {
					config.keyboard = String(keyboard) !== 'false';
				}
				var instance = bs.Dialog.getOrCreateInstance(dialog, config);
				if (typeof arg == 'string') {
					call(instance, arg);
				} else if (!arg || arg.show !== false) {
					instance.show();
				}
			};
			bs ? run() : queue.push(run);
		});
	};

	$(document).on('click', '.modal [data-dismiss="modal"], .modal [data-bs-dismiss="modal"]', function(e) {
		e.preventDefault();
		$(this).closest('.modal').modal('hide');
	});

	// Editor windows appended to body are inert behind a native modal dialog.
	window.zmiAttachEditorDialog = function(editor, popup, backdrop, fullscreenPopup) {
		var dialog = editor.closest('dialog.zmi-compat-dialog[open]');
		if (!dialog || !popup) {
			return null;
		}
		var elements = [backdrop, popup].filter(function(el) { return !!el; });
		var saved = elements.map(function(el) {
			return {
				element: el, parent: el.parentNode, next: el.nextSibling,
				translate: el.style.translate, width: el.style.width, height: el.style.height
			};
		});
		elements.forEach(function(el) { dialog.appendChild(el); });
		function position() {
			var rect = dialog.getBoundingClientRect();
			elements.forEach(function(el) {
				el.style.translate = -rect.left + 'px ' + -rect.top + 'px';
				if (el === backdrop || fullscreenPopup) {
					el.style.width = '100vw';
					el.style.height = '100vh';
				}
			});
		}
		position();
		window.addEventListener('resize', position);
		window.addEventListener('scroll', position, true);
		return function() {
			window.removeEventListener('resize', position);
			window.removeEventListener('scroll', position, true);
			saved.forEach(function(item) {
				var el = item.element;
				el.style.translate = item.translate;
				el.style.width = item.width;
				el.style.height = item.height;
				if (el.parentNode && item.parent) {
					item.parent.insertBefore(el, item.next && item.next.parentNode === item.parent ? item.next : null);
				}
			});
		};
	};

	// Dropdowns: Bootstrap 6 has "menus" with other markup and closing rules.
	// ZMS relies on those of Bootstrap 4, e.g. to hold back the opening click
	// until a menu is loaded, so they are provided here.
	var TOGGLE = '[data-toggle="dropdown"]';

	// Position like Popper does for Bootstrap 4, whose offsets and x-placement
	// attribute ZMS styles refer to. Menus in navbars are positioned by CSS.
	function position(toggle, menu) {
		var $parent = $(toggle).parent();
		if ($parent.closest('.navbar').length) {
			return;
		}
		var placement = $parent.hasClass('dropup') ? 'top' : $parent.hasClass('dropleft') ? 'left' : 'bottom';
		var end = placement != 'left' && $(menu).hasClass('dropdown-menu-right');
		$.extend(menu.style, {position: 'absolute', top: '0', left: '0', right: 'auto', bottom: 'auto', transform: 'none'});
		var ref = toggle.getBoundingClientRect();
		var width = $(menu).outerWidth(true), height = $(menu).outerHeight(true);
		// Flip to the other side if there is no space
		if (placement == 'bottom' && ref.bottom + height > window.innerHeight && ref.top >= height) {
			placement = 'top';
		} else if (placement == 'top' && ref.top < height) {
			placement = 'bottom';
		} else if (placement == 'left' && ref.left < width) {
			placement = 'right';
		}
		var x = end ? ref.right - width : ref.left;
		var y = placement == 'top' ? ref.top - height : ref.bottom;
		if (placement == 'left' || placement == 'right') {
			x = placement == 'left' ? ref.left - width : ref.right;
			// Shift up to not exceed the document
			var top = -window.scrollY;
			y = Math.max(top, Math.min(ref.top, top + document.documentElement.scrollHeight - height));
		}
		var origin = menu.offsetParent.getBoundingClientRect();
		x = Math.round(x - origin.left - menu.offsetParent.clientLeft);
		y = Math.round(y - origin.top - menu.offsetParent.clientTop);
		menu.style.transform = 'translate3d(' + x + 'px, ' + y + 'px, 0)';
		menu.setAttribute('x-placement', placement + (end ? '-end' : '-start'));
	}

	function toggleDropdown(toggle, show) {
		var $parent = $(toggle).parent();
		var menu = $parent.find('.dropdown-menu')[0];
		var event = $.Event((show ? 'show' : 'hide') + '.bs.dropdown', {relatedTarget: toggle});
		if (!menu) {
			return;
		}
		$parent.trigger(event);
		if (event.isDefaultPrevented()) {
			return;
		}
		$(toggle).attr('aria-expanded', show);
		$parent.toggleClass('show', show);
		$(menu).toggleClass('show', show);
		if (show) {
			position(toggle, menu);
		}
		$parent.trigger($.Event((show ? 'shown' : 'hidden') + '.bs.dropdown', {relatedTarget: toggle}));
	}

	function openDropdowns() {
		return $('.dropdown-menu.show').parent().children(TOGGLE);
	}

	function closeDropdowns() {
		openDropdowns().each(function() { toggleDropdown(this, false); });
	}

	$(document).on('click', TOGGLE, function(e) {
		e.preventDefault();
		e.stopPropagation();
		if (!$(this).is(':disabled, .disabled')) {
			var show = !$(this).parent().hasClass('show');
			closeDropdowns();
			if (show) {
				toggleDropdown(this, true);
			}
		}
	});

	// As Bootstrap 4: inputs and forms within a dropdown keep it open
	$(document).on('click', function(e) {
		if (!$(e.target).closest('.dropdown-menu input, .dropdown-menu textarea, .dropdown form').length) {
			closeDropdowns();
		}
	});

	$(document).on('keydown', TOGGLE + ', .dropdown-menu', function(e) {
		if ((e.key !== 'ArrowDown' && e.key !== 'ArrowUp') ||
				$(e.target).is('input, textarea, select')) {
			return;
		}
		var $parent = $(this).parent();
		var $toggle = $parent.children(TOGGLE).first();
		if (!$toggle.length || $toggle.is(':disabled, .disabled')) {
			return;
		}
		e.preventDefault();
		e.stopPropagation();
		if (!$parent.hasClass('show')) {
			closeDropdowns();
			toggleDropdown($toggle[0], true);
			$toggle.trigger('focus');
			return;
		}
		var $items = $parent.find('.dropdown-menu .dropdown-item:not(.disabled):not(:disabled):visible');
		var index = $items.index(e.target);
		index = e.key === 'ArrowUp' ? Math.max(0, index - 1) : Math.min($items.length - 1, index + 1);
		$items.eq(index).trigger('focus');
	});

	$(document).on('keydown', function(e) {
		var $open = e.key === 'Escape' ? openDropdowns() : $();
		if ($open.length) {
			closeDropdowns();
			$open.first().trigger('focus');
		}
	});

	// Add the data-bs-* attributes of Bootstrap 6 to Bootstrap 4 markup, also
	// if it is loaded later on. Tooltips and popovers are left out, because
	// Bootstrap 6 would show them without being initialized.
	var TOGGLES = {collapse: 'collapse', tab: 'tab', pill: 'tab', button: 'button'};
	var SELECTOR = '[data-toggle], [data-parent], [data-dismiss="alert"]';

	function copy(el, from, to, value) {
		if (el.hasAttribute(from) && !el.hasAttribute(to)) {
			el.setAttribute(to, value || el.getAttribute(from));
		}
	}

	function upgrade(el) {
		var toggle = TOGGLES[el.getAttribute('data-toggle')];
		if (toggle) {
			copy(el, 'data-toggle', 'data-bs-toggle', toggle);
			copy(el, 'data-target', 'data-bs-target');
		}
		if (el.getAttribute('data-dismiss') === 'alert') {
			copy(el, 'data-dismiss', 'data-bs-dismiss');
		}
		copy(el, 'data-parent', 'data-bs-parent');
	}

	function upgradeTree(node) {
		if (node.nodeType === Node.ELEMENT_NODE) {
			if (node.matches(SELECTOR)) {
				upgrade(node);
			}
			node.querySelectorAll(SELECTOR).forEach(upgrade);
		}
	}

	upgradeTree(document.documentElement);
	new MutationObserver(function(mutations) {
		mutations.forEach(function(mutation) {
			mutation.type === 'attributes' ? upgrade(mutation.target) : mutation.addedNodes.forEach(upgradeTree);
		});
	}).observe(document.documentElement, {
		childList: true, subtree: true,
		attributeFilter: ['data-toggle', 'data-target', 'data-parent', 'data-dismiss']
	});

	// Re-trigger Bootstrap 6 events as jQuery events with Bootstrap 4 names
	$.each({dialog: 'modal', menu: 'dropdown', tab: 'tab', collapse: 'collapse', tooltip: 'tooltip', popover: 'popover'}, function(name6, name4) {
		['show', 'shown', 'hide', 'hidden'].forEach(function(type) {
			document.addEventListener(type + '.bs.' + name6, function(e) {
				var target = e.target;
				if (name6 === 'dialog') {
					if (!$(target).hasClass('zmi-compat-dialog')) {
						return;
					}
					// Like Bootstrap 4 focus the dialog, not its close button
					if (type === 'shown' && $(document.activeElement).is('.close')) {
						target.focus();
					}
					target = target.parentNode;
				}
				var event = $.Event(type + '.bs.' + name4, {relatedTarget: e.relatedTarget});
				$(target).trigger(event);
				if (event.isDefaultPrevented()) {
					e.preventDefault();
				} else if (name6 === 'dialog' && (type === 'show' || type === 'hidden')) {
					$(target).toggleClass('show', type === 'show');
				}
			}, true);
		});
	});
})(window.jQuery);
