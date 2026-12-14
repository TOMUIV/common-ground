"""Build the two offline views from a fixed list of text files."""

import argparse
import hashlib
import io
import json
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent
TYPES = """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="json" ContentType="application/json"/>
<Default Extension="cjs" ContentType="application/javascript"/>
<Default Extension="mjs" ContentType="application/javascript"/>
<Default Extension="vsixmanifest" ContentType="text/xml"/>
</Types>"""
MANIFEST = """<PackageManifest Version="2.0.0" xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011">
<Metadata>
<Identity Language="en-US" Id="{name}" Version="{version}" Publisher="{publisher}"/>
<DisplayName>{displayName}</DisplayName>
<Description xml:space="preserve">{description}</Description>
<Properties><Property Id="Microsoft.VisualStudio.Code.Engine" Value="{engine}"/></Properties>
</Metadata>
<Installation><InstallationTarget Id="Microsoft.VisualStudio.Code"/></Installation>
<Dependencies/>
<Assets><Asset Type="Microsoft.VisualStudio.Code.Manifest" Path="extension/package.json" Addressable="true"/></Assets>
</PackageManifest>"""


def archive(files):
    stream = io.BytesIO()
    with ZipFile(stream, "w") as z:
        for name, text in files.items():
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, text.encode("utf8"))
    return stream.getvalue()


def builds():
    def read(name):
        return (ROOT / name).read_text(encoding="utf8")

    pkg = json.loads(read("package.json"))
    fields = {key: escape(pkg[key], {'"': "&quot;"}) for key in
              ("name", "version", "publisher", "displayName", "description")}
    fields["engine"] = escape(pkg["engines"]["vscode"], {'"': "&quot;"})
    tui = {key: pkg[key] for key in ("name", "version", "private", "exports")}
    del pkg["exports"]
    return {
        "common-ground-terminal.zip": archive({
            "common-ground-terminal/status.mjs": read("status.mjs"),
            "common-ground-terminal/desk.mjs": read("desk.mjs"),
        }),
        "common-ground.vsix": archive({
            "[Content_Types].xml": TYPES,
            "extension.vsixmanifest": MANIFEST.format(**fields),
            "extension/package.json": json.dumps(pkg),
            "extension/vscode.cjs": read("vscode.cjs"),
            "extension/desk.mjs": read("desk.mjs"),
        }),
        "common-ground-opencode.zip": archive({
            "common-ground/package.json": json.dumps(tui),
            "common-ground/tui.tsx": read("tui.tsx"),
            "common-ground/desk.mjs": read("desk.mjs"),
        }),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory")
    dest = parser.parse_args().output
    packages = builds()
    dest.mkdir()
    for name, content in packages.items():
        with (dest / name).open("xb") as stream:
            stream.write(content)
        print(hashlib.sha256(content).hexdigest(), name)
