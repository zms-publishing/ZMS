/*
 * @see http://nicolas.rudas.info/jQuery/getPlugin/
 */
 
function pluginLanguage() {
	return getZMILangStr('LOCALE',{'nocache':""+new Date()});
}

/**
 * jQuery UI Autocomplete
 */
function zmiAutocomplete(s, o) {
	pluginAutocomplete(s,function() {
		$(s).each(function() {
			var $input = $(this);
			var options = $.extend({}, o);
			var meta = document.querySelector('meta[name="zmi_bootstrap"]');
			var $dialog = $input.closest('.modal-dialog');
			if (meta && meta.content === '6' && $dialog.length && !options.appendTo) {
				options.appendTo = $dialog[0];
				options.forceFixPosition = true;
			}
			$input.autocomplete(options);
			if (!$input.prev().is('.input-group-prepend')) {
				$input.before('<div class="input-group-prepend"><span class="input-group-text"><i class="fas fa-search"></i></span></div>');
				$input.closest('.col-sm-10,td,.col-sm-9.col-md-10').wrapInner('<div class="input-group"></div>');
			}
		});
	});
}


/**
 * ZMSLightbox
 */
function pluginFancybox(s, c) {
	$.plugin('zmslightbox',{
		files: ['/++resource++zms_/jquery/zmslightbox/zmslightbox.js',
				'/++resource++zms_/jquery/zmslightbox/zmslightbox.css']
		});
	$.plugin('zmslightbox').get(s,c);
}

function showFancybox($sender) {
	pluginFancybox('body',function() {
			show_zmslightbox($sender);
		});
	return false;
}


/**
 * Autocomplete
 * @see http://bassistance.de/jquery-plugins/jquery-plugin-autocomplete/
 */
function pluginAutocomplete(s, c) {
	$.plugin('autocomplete',{
		files: ['/++resource++zms_/jquery/autocomplete/jquery.autocomplete.min.js',
				'/++resource++zms_/jquery/autocomplete/jquery.autocomplete.css']
	});
	$.plugin('autocomplete').get(s,c);
}


/**
 * Sortable
 * @see https://github.com/lukasoppermann/html5sortable
 */
function pluginSortable(s, c) {
	$.plugin('sortable',{
		files: ['/++resource++zms_/jquery/sortable/html5sortable.min.js',
				'/++resource++zms_/jquery/sortable/html5sortable.css']
	});
	$.plugin('sortable').get(s,c);
}


/**
 * jquery-cropper - the jQuery Image Cropping Plugin
 * @see https://github.com/fengyuanchen/jquery-cropper/
 */
function runPluginCropper(c) {
	// Hint: Load Cropper.js first, jquery-cropper needs window.Cropper when it runs.
	$.plugin('cropperjs',{
		files: [
			'/++resource++zms_/jquery/cropper/cropper.css',
			'/++resource++zms_/jquery/cropper/cropper.min.js'
		]
	});
	$.plugin('cropper',{
		files: [
			'/++resource++zms_/jquery/cropper/jquery-cropper.min.js'
		]
	});
	$.plugin('cropperjs').get('body',function() {
		$.plugin('cropper').get('body',c);
	});
}
