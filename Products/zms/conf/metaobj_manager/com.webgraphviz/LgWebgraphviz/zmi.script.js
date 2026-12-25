$(function() {
		$("#exportBtn").click(function() {
				var action = this.form.action;
				$("input[name='path_']",this.form).remove();
				$(this.form).append('<input type="hidden" name="path_" value="export"/>');
				this.form.action = 'LgWebgraphviz_pathhandler';
				this.form.target = '_blank';
				this.form.submit();
				this.form.action = action;
				this.form.action = '_self';
				return false;
			});
		$("#importBtn").click(function() {
				var action = this.form.action;
				$("input[name='path_']",this.form).remove();
				$(this.form).append('<input type="hidden" name="path_" value="import"/>');
				this.form.action = 'LgWebgraphviz_pathhandler';
				this.form.target = '_blank';
				this.form.submit();
				this.form.action = action;
				this.form.action = '_self';
				return false;
			});
	});