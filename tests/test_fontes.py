import pytest

import fontes


@pytest.mark.parametrize('url,vid', [
    ('https://www.youtube.com/watch?v=jNQXAC9IVRw', 'jNQXAC9IVRw'),
    ('https://youtu.be/jNQXAC9IVRw?t=10', 'jNQXAC9IVRw'),
    ('https://www.youtube.com/shorts/jNQXAC9IVRw', 'jNQXAC9IVRw'),
    ('https://m.youtube.com/watch?feature=share&v=jNQXAC9IVRw', 'jNQXAC9IVRw'),
    ('https://www.instagram.com/reel/abc/', None),
])
def test_id_youtube(url, vid):
    assert fontes.id_youtube(url) == vid


def test_tipo_fonte(tmp_path):
    arq = tmp_path / 'v.mp4'
    arq.write_bytes(b'x')
    assert fontes.tipo_fonte('https://youtu.be/jNQXAC9IVRw') == 'youtube'
    assert fontes.tipo_fonte('https://www.instagram.com/reel/Cxyz/') == 'instagram'
    assert fontes.tipo_fonte('https://vimeo.com/1') == 'url'
    assert fontes.tipo_fonte(str(arq)) == 'arquivo'
    with pytest.raises(ValueError):
        fontes.tipo_fonte('nao-existe.mp4')


def test_url_canonica():
    assert fontes.url_youtube_canonica('https://youtu.be/jNQXAC9IVRw?si=x') == 'https://www.youtube.com/watch?v=jNQXAC9IVRw'


@pytest.mark.parametrize('entrada,esperado', [
    ('90', 90), ('1:30', 90), ('01:02:03', 3723), ('1:30.5', 90.5), (None, None), ('', None), (12, 12),
])
def test_para_segundos(entrada, esperado):
    assert fontes.para_segundos(entrada) == esperado


def test_para_segundos_invalido():
    with pytest.raises(ValueError):
        fontes.para_segundos('um minuto')


def test_relogio():
    assert fontes.relogio(5) == '00:05'
    assert fontes.relogio(3723) == '1:02:03'
