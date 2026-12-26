"""Fail closed if an APK bundles a deployment server or remote bridge."""
import json
import pathlib
import sys
import zipfile

with zipfile.ZipFile(pathlib.Path(sys.argv[1])) as apk:
    config = json.loads(apk.read("assets/capacitor.config.json"))
    assert config["appId"] == "org.giftgoblin.app"
    server = config.get("server", {})
    assert not server.get("url") and not server.get("cleartext")
    assert server.get("hostname") == "localhost"
    assert server.get("androidScheme") == "https"
    assert not server.get("allowNavigation")
    assert not config.get("android", {}).get("allowMixedContent")
    plugins = json.loads(apk.read("assets/capacitor.plugins.json"))
    assert not any("push" in str(p).lower() for p in plugins)
    assert not any("google-services.json" in name.lower() for name in apk.namelist())
print("Bundled server and native bridge privacy checks passed")
