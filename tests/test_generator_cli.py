import sys
from pathlib import Path

import jinja2
import pytest
import yaml
from func_adl_servicex_type_generator import generator, package


@pytest.mark.parametrize(
    "version,suffix", [("v1.0b2", "b2"), ("1.0a3", "a3"), ("1.0", "")]
)
def test_generate_distribution(tmp_path, monkeypatch, version, suffix):
    model = tmp_path / "types.yaml"
    model.write_text(
        yaml.safe_dump(
            {
                "classes": [{"python_name": "xAOD.Jet", "cpp_name": "xAOD::Jet"}],
                "collections": [
                    {
                        "collection_name": "Jets",
                        "python_container_type": "Iterable[xAOD.Jet]",
                        "python_item_type": "xAOD.Jet",
                        "cpp_item_type": "xAOD::Jet",
                        "cpp_container_type": "DataVector<xAOD::Jet>",
                        "link_libraries": [],
                    }
                ],
                "metadata": [],
                "files": [
                    {
                        "name": "helper.py",
                        "contents": ["value = 1"],
                        "init_lines": ["from .helper import value"],
                    }
                ],
                "config": {"atlas_release": "25.2.80", "dataset_types": []},
            }
        )
    )
    output = tmp_path / "generated"
    output.mkdir()
    (output / "stale").touch()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "sx_type_gen",
            str(model),
            "--version",
            version,
            "--output_directory",
            str(output),
            "--distribution-prefix",
            "test-",
        ],
    )
    assert generator.run() == 0
    metadata = (output / "pyproject.toml").read_text()
    assert 'name = "test-func_adl_servicex_xaodr25"' in metadata
    assert f'version = "1.0.25.2.80{suffix}"' in metadata
    assert (output / "func_adl_servicex_xaodr25/helper.py").read_text() == "value = 1\n"
    assert not (output / "stale").exists()


@pytest.mark.parametrize("escape,expected", [(False, "<a>"), (True, "&lt;a&gt;")])
def test_nested_render_escapes_once(escape, expected):
    env = jinja2.Environment(autoescape=escape)
    package.prep_jinja2_env(env)
    template = env.from_string("{{ inner | subrender }}")
    assert template.render(inner="{{ name }}", name="<a>") == expected
    assert template.render(inner=None) == "None"


def test_merge_scaffolding_with_package_specific_templates(tmp_path):
    template = tmp_path / "template"
    for name, content in [
        ("src/shared.py", "common"),
        ("example/shared.py", "original"),
        ("example/extra.py", "extra"),
    ]:
        path = template / "package" / (name + ".jinja")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    output = tmp_path / "output"
    package.template_package_scaffolding(
        {"package_name": "example"}, template, output, []
    )
    assert (output / "example/shared.py").read_text() == "common\n"
    assert (output / "example/extra.py").read_text() == "extra\n"


def test_missing_and_generic_model_types(tmp_path):
    from func_adl_servicex_type_generator.data_model import class_info

    assert package.cpp_collection_element(None, {}) is None
    assert package.count_pointer_depth(None) == 0
    assert package.py_type_from_cpp("T", {}) == "T"
    with pytest.raises(RuntimeError, match="class name is None"):
        package.py_type_from_cpp(None, {})
    cls = class_info("Jet", "Jet", [], None, None, "jet.hpp", behaviors=["Absent"])
    with pytest.raises(
        RuntimeError, match="Unknown behavior class Absent for class Jet"
    ):
        package.write_out_classes(
            [cls],
            Path(generator.__file__).parent / "template",
            tmp_path,
            "example",
            [""],
            "21",
        )
