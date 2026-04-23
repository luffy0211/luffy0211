import urllib.request, re, json, time
time.sleep(3)
r = urllib.request.urlopen('http://127.0.0.1:4040/')
data = r.read().decode()
m = re.search(r'window\.data\s*=\s*JSON\.parse\("(.+?)"\);', data)
if m:
    raw = m.group(1).replace('\\"', '"').replace('\\\\', '\\')
    obj = json.loads(raw)
    for t in obj.get('UiState', {}).get('Tunnels', []):
        print(t['PublicUrl'])
