from urllib.parse import urlparse
from opensearchpy import OpenSearch, RequestsHttpConnection

# Helper function preferring zms.conf over ZMI-configured ZMS configuration property
def _get_system_property(zmscontext, key, default=None):
	config_value = zmscontext.getConfProperty('_'+key, None)
	if config_value is None:
		config_value = zmscontext.getConfProperty(key, default)
	return config_value


def opensearch_get_client(self, REQUEST=None):
	# ${opensearch.url:https://localhost:9200, https://localhost:9201}
	# ${opensearch.url.timeout:3}
	# ${opensearch.username:admin}
	# ${opensearch.password:admin}
	# ${opensearch.ssl.verify:}

	zmscontext = self
	# Check if the method is called from a ZMS context
	try:
		url_string = _get_system_property(zmscontext, 'opensearch.url')
	except:
		# Fallback if the method is not called from ZMS context
		zmscontext = self.content
		url_string = _get_system_property(zmscontext, 'opensearch.url', 'https://localhost:9200')


	urls = [url.strip().rstrip('/') for url in url_string.split(',')]
	hosts = []
	use_ssl = False
	# Process (multiple) url(s) (host, port, ssl)
	if not urls:
		return None
	else:
		for url in urls:
			if urlparse(url).hostname:
				hosts.append( { \
					'host':urlparse(url).hostname, \
					'port':urlparse(url).port } \
				)
			else:
				# Ignore URL without valid hostname
				urls.remove(url)
			if urlparse(url).scheme=='https':
				use_ssl = True
	timeout = float(_get_system_property(zmscontext, 'opensearch.url.timeout', 3))
	verify = bool(_get_system_property(zmscontext, 'opensearch.ssl.verify', False))
	username = _get_system_property(zmscontext, 'opensearch.username', 'admin')
	password = _get_system_property(zmscontext, 'opensearch.password', 'admin')
	auth = (username,password)
	
	# CAVE: connection_class RequestsHttpConnection
	client = OpenSearch(
		urls,
		connection_class=RequestsHttpConnection,
		http_compress = False,
		http_auth = auth,
		use_ssl = use_ssl,
		verify_certs = verify,
		ssl_assert_hostname = verify,
		ssl_show_warn = False,
		timeout = timeout,
	)
	return client