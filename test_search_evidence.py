"""Offline Chromium fixtures for evidence extraction. No network or model."""
from base64 import urlsafe_b64encode
from playwright.sync_api import sync_playwright
from public_queries import EXTRACT, snapshot
from replanner import PROBE


def wrapped(url):
    value = urlsafe_b64encode(url.encode()).decode().rstrip('=')
    return 'https://www.bing.com/ck/a?p=tracking&u=a1' + value


def test_search_evidence():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge')
        page = browser.new_page(offline=True)
        page.route('**/*', lambda route: route.fulfill(content_type='text/html', body='<main></main>'))
        page.goto('https://www.bing.com/search?q=fixture')
        script = PROBE.replace('/*CHECK*/', EXTRACT)
        direct = 'https://example.org/docs'
        urls = [wrapped(direct + '?utm_source=tracking#intro'), direct,
                'https://example.org/about?msclkid=tracking', wrapped('https://example.org/login'),
                wrapped('https://example.org/doc?id=private'), 'https://example.org/doc?utm_source=ok&session=private',
                wrapped('http://example.org/'), wrapped('https://localhost/private'),
                wrapped('https://user:pass@example.org/'), 'https://www.bing.com/ck/a?u=a1bad',
                'https://example.org/delete', 'https://example.org/me%40email.com']
        fixture = '<main id="b_results"><div class="b_algo">' + ''.join(
            f'<h2><a href="{url}">Page {n}</a></h2>' for n,url in enumerate(urls)) + (
            '<h2 hidden><a href="https://example.org/hidden">Hidden</a></h2></div></main>')
        page.set_content(fixture)
        data = page.evaluate(script)
        assert data['found'] and snapshot(data)['links'] == [
            ('Page 0', direct), ('Page 2','https://example.org/about')]
        assert 'tracking' not in str(data['links'])
        page.set_content('Access Denied' + fixture)
        assert page.evaluate(script) == {'state':'denied'}
        page.set_content('<main>Navigation only ' + 'x'*80 + '</main>')
        assert not page.evaluate(script)['found']
        page.goto('https://example.org/article')
        page.set_content(fixture)
        assert 'Page 0' not in str(snapshot(page.evaluate(script))['links'])
        browser.close()


if __name__ == '__main__':
    test_search_evidence()
    print('PASS: offline search evidence')
