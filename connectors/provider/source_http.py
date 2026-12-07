"""Configured upstream GET transport. Secrets are read locally and never returned."""
import json,re,ssl,urllib.request,urllib.error,urllib.parse
MAX_DATA=16*1024*1024

def configuration(home):
    try:spec=json.loads((home/'source.json').read_text())
    except (OSError,ValueError):raise ValueError('Cannot read valid source.json') from None
    if not isinstance(spec,dict):raise ValueError('source.json must be an object')
    return spec

def http_settings(home,spec):
    url=spec.get('url')
    if not isinstance(url,str) or not url or any(ord(c)<33 for c in url):raise ValueError('Set url explicitly in source.json')
    try:
        parts=urllib.parse.urlsplit(url);port=parts.port
    except ValueError:raise ValueError('Invalid source URL') from None
    if parts.scheme not in ('https','http') or not parts.hostname or parts.username is not None or parts.password is not None or parts.fragment:raise ValueError('Source URL must be HTTP(S), without userinfo or fragment')
    if parts.scheme=='http' and spec.get('allow_http') is not True:raise ValueError('Source uses unencrypted HTTP; set allow_http: true only for the intended HTTP source')
    if 'cookie_file' in spec:raise ValueError('Move cookie_file into auth: {"type":"cookie","file":"..."}; url is required')
    auth=spec.get('auth',{'type':'none'})
    if not isinstance(auth,dict):raise ValueError('auth must be an object')
    kind=auth.get('type','none');headers={'Accept':'application/json','Accept-Encoding':'identity'}
    if kind not in ('none','cookie','bearer','header'):raise ValueError('auth.type must be none, cookie, bearer or header')
    if kind!='none':
        filename=auth.get('file')
        if not isinstance(filename,str) or not filename:raise ValueError('auth.file must name a local secret file')
        try:
            path=home/filename
            if path.stat().st_size>16384:raise ValueError('Auth file exceeds 16 KiB')
            value=path.read_text().strip()
        except OSError:raise ValueError('Cannot read auth.file; verify local file and permissions') from None
        if not value or '\r' in value or '\n' in value or any(ord(c)<32 for c in value):raise ValueError('Auth file must contain one nonempty header value')
        if kind=='cookie':name='Cookie'
        elif kind=='bearer':name='Authorization';value='Bearer '+value
        else:
            name=auth.get('header','')
            if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9-]{0,79}',name):raise ValueError('Invalid auth.header')
            if name.lower() in ('host','cookie','authorization','proxy-authorization','content-length','transfer-encoding','connection','accept-encoding'):raise ValueError('Reserved auth.header; use cookie or bearer authentication mode')
        try:value.encode('latin-1')
        except UnicodeEncodeError:raise ValueError('Auth value must be HTTP-header compatible') from None
        headers[name]=value
    timeout=spec.get('timeout_seconds',35)
    if not isinstance(timeout,(int,float)) or isinstance(timeout,bool) or not 1<=timeout<=60:raise ValueError('timeout_seconds must be between 1 and 60')
    return url,headers,timeout,{'source_origin':parts.scheme+'://'+parts.netloc,'authentication':kind,'transport_encrypted':parts.scheme=='https'}

def fetch_http(home,spec):
    url,headers,timeout,summary=http_settings(home,spec)
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args):return None
    opener=urllib.request.build_opener(NoRedirect,urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    try:
        with opener.open(urllib.request.Request(url,headers=headers,method='GET'),timeout=timeout) as response:
            if response.status!=200:raise RuntimeError('TMS source returned HTTP '+str(response.status))
            body=response.read(MAX_DATA+1)
    except urllib.error.HTTPError as e:
        status=e.code;e.close()
        if 300<=status<400:raise RuntimeError('TMS source redirected; configure the final trusted URL explicitly') from None
        raise RuntimeError('TMS source returned HTTP '+str(status)) from None
    except (urllib.error.URLError,TimeoutError,OSError):raise RuntimeError('TMS source connection failed; check URL, network, TLS CA and timeout') from None
    if len(body)>MAX_DATA:raise ValueError('Source exceeds 16 MiB demo limit')
    return body
