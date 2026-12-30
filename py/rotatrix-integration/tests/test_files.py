import subprocess
import sys

import pytest

from rotatrix_integration.files import remove_entry, replace_directory


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows directory junctions')
@pytest.mark.parametrize('link', [False, True])
def test_replace_junction_to_source_preserves_source(tmp_path, link):
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'sentinel').write_text('preserved')
    destination = tmp_path / 'destination'
    subprocess.run(['cmd', '/c', 'mklink', '/J', str(destination), str(source)],
                   check=True, capture_output=True)
    assert destination.is_junction()
    try:
        try:
            replace_directory(source, destination, link=link)
        except OSError as error:
            if link and error.winerror == 1314:
                pytest.skip('Creating symbolic links requires Windows Developer Mode or privilege')
            raise
        assert destination.is_symlink() == link
        assert not destination.is_junction()
        assert (destination / 'sentinel').read_text() == 'preserved'
        assert not list(tmp_path.glob('.rotatrix-*'))
    finally:
        remove_entry(destination)
    assert (source / 'sentinel').read_text() == 'preserved'


def test_replace_directory_rejects_source_itself(tmp_path):
    (tmp_path / 'sentinel').write_text('preserved')
    with pytest.raises(ValueError, match='Source and destination must differ'):
        replace_directory(tmp_path, tmp_path)
    assert (tmp_path / 'sentinel').read_text() == 'preserved'
