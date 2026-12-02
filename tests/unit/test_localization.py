import gzip

from mtgather.management.commands.localize_cards import read_bulk_names


def write_bulk(tmp_path, rows):
    path = tmp_path / "bulk.jsonl.gz"
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        for row in rows:
            handle.write(row + "\n")
    return str(path)


def test_read_bulk_names_collects_supported_languages(tmp_path):
    path = write_bulk(
        tmp_path,
        [
            '{"name":"Lightning Strike","lang":"fr","printed_name":"Frappe foudroyante","image_uris":{"normal":"https://img/fr.jpg"}}',
            '{"name":"Lightning Strike","lang":"es","printed_name":"Descarga de rayos","image_uris":{"normal":"https://img/es.jpg"}}',
            '{"name":"Lightning Strike","lang":"en"}',
            '{"name":"Lightning Strike","lang":"de","printed_name":"Blitzschlag","image_uris":{"normal":"https://img/de.jpg"}}',
        ],
    )
    names = read_bulk_names(path)
    assert names["Lightning Strike"]["fr"] == {
        "name": "Frappe foudroyante",
        "image": "https://img/fr.jpg",
    }
    assert names["Lightning Strike"]["es"]["name"] == "Descarga de rayos"
    assert set(names["Lightning Strike"]) == {"fr", "es", "de"}


def test_read_bulk_names_falls_back_to_the_first_face_image(tmp_path):
    path = write_bulk(
        tmp_path,
        [
            '{"name":"Adventure","lang":"fr","printed_name":"Aventure","card_faces":[{"image_uris":{"normal":"https://img/face.jpg"}}]}'
        ],
    )
    assert read_bulk_names(path)["Adventure"]["fr"]["image"] == "https://img/face.jpg"


def test_read_bulk_names_skips_rows_without_printed_name(tmp_path):
    path = write_bulk(tmp_path, ['{"name":"Island","lang":"fr"}'])
    assert read_bulk_names(path) == {}


def test_read_bulk_names_skips_unsupported_language(tmp_path):
    path = write_bulk(tmp_path, ['{"name":"Island","lang":"he","printed_name":"אי"}'])
    assert read_bulk_names(path) == {}


def test_read_bulk_names_truncates_long_names(tmp_path):
    long_name = "x" * 300
    path = write_bulk(tmp_path, ['{"name":"Island","lang":"fr","printed_name":"%s"}' % long_name])
    assert len(read_bulk_names(path)["Island"]["fr"]["name"]) == 120


def test_read_bulk_names_survives_a_broken_line(tmp_path):
    path = write_bulk(
        tmp_path,
        [
            "{not json",
            '{"name":"Island","lang":"fr","printed_name":"Île","image_uris":{"normal":"https://img/fr.jpg"}}',
        ],
    )
    assert read_bulk_names(path) == {
        "Island": {"fr": {"name": "Île", "image": "https://img/fr.jpg"}}
    }
