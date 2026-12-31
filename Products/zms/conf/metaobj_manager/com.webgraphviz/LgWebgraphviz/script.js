$(function() {
	var graphviz_svg_div = $('#graphviz_svg_div');
	graphviz_svg_div.html("");
	var data = $('#graphviz_data').val();
	// Generate the Visualization of the Graph into "svg".
	var svg = Viz(data, "svg");
	graphviz_svg_div.html(svg);
	// Resize to fit.
	var $svg = $("svg");
	var h = $svg.outerHeight();
	var w = $svg.outerWidth();
	$svg.css({width:'100%'});
	$svg.css({height:$svg.outerWidth()/w*h});
	$(".glyphicon-zoom-in").parent().click(function() {
				var h = $svg.outerHeight();
				var w = $svg.outerWidth();
				$svg.css({height:h*1.2,width:w*1.2});
			});
	$(".glyphicon-zoom-out").parent().click(function() {
				var h = $svg.outerHeight();
				var w = $svg.outerWidth();
				$svg.css({height:h/1.2,width:w/1.2});
			});
	$(".glyphicon-refresh").parent().click(function() {diagram()});
	$(".glyphicon-download-alt").parent().click(function() {
			var id = $(this).attr("data-id");
			var svg = $("svg").clone().wrap("<div/>").parent().html();
			svg = svg.replace(/href="(.*?)"/gi,'href="#"');
			svg = svg.replace(/<</gi,'&lt;&lt;');
			svg = svg.replace(/>>/gi,'&gt;&gt;');
			$("form[name='form-download']").remove();
			$("body").append(''
					+'<form class="hidden" name="form-download" action="'+id+'/LgWebgraphviz_pathhandler" method="post" target="_blank">'
						+'<input name="path_" value="download|image/svg+xml;charset=utf-8|inline;filename=visio.svg">'
						+'<textarea name="value_">'
							+'<?xml version="1.0" encoding="UTF-8" standalone="no"?>'
							+'<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">'
							+svg
						+'</textarea>'
					+'</form>'
					);
			$("form[name='form-download']").submit();
		});
	$(".glyphicon-eye-open").parent().click(function() {$("#graphviz_data").toggle()});
});