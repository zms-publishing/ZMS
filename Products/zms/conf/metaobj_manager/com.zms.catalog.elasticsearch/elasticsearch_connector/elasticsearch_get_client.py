from urllib.parse import urlparse
from opensearchpy import OpenSearch, RequestsHttpConnection

# Helper function preferring zms.conf over ZMI-configured ZMS configuration property
def _get_system_property(zmscontext, key, default=None):
	config_value = zmscontext.getConfProperty('_'+key, None)
	if config_value is None:
		config_value = zmscontext.getConfProperty(key, default)
	return config_value


def elasticsearch_get_client(self):
	# ${elasticsearch.url:https://localhost:9200, https://localhost:9201}
	# ${elasticsearch.url.timeout}
	# ${elasticsearch.username:admin}
	# ${elasticsearch.password:admin}
	# ${elasticsearch.ssl.verify:}

	zmscontext = self
	# Check if the method is called from a ZMS context
	try:
		url_string = _get_system_property(zmscontext, 'elasticsearch.url')
	except:
		# Fallback if the method is not called from ZMS context
		zmscontext = self.content
		url_string = _get_system_property(zmscontext, 'elasticsearch.url', 'https://localhost:9200')

	urls = [url.strip().rstrip('/') for url in url_string.split(',')]
	hosts = []
	use_ssl = False
	# Process (multiple) url(s) (host, port, ssl)
	if not urls:
		return None
	else:
		for url in urls:
			hosts.append( { \
					'host':urlparse(url).hostname, \
					'port':urlparse(url).port } \
				)
			if urlparse(url).scheme=='https':
				use_ssl = True
	timeout = float(_get_system_property(zmscontext, 'elasticsearch.url.timeout', 3))
	verify = bool(_get_system_property(zmscontext, 'elasticsearch.ssl.verify', False))
	username = _get_system_property(zmscontext, 'elasticsearch.username', 'admin')
	password = _get_system_property(zmscontext, 'elasticsearch.password', 'admin')
	auth = (username,password)
	
	client = OpenSearch(
		hosts = hosts,
		http_compress = False, # enables gzip compression for request bodies
		http_auth = auth,
		use_ssl = use_ssl,
		verify_certs = verify,
		ssl_assert_hostname = False,
		ssl_show_warn = False,
		timeout = timeout,
	)
	return client