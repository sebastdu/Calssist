# Junta bootloader + tabela de partições + programa num só ficheiro (firmware.merged.bin).
# O Wokwi for VS Code precisa disto para usar o nosso partitions.csv (e o LittleFS funcionar).
import os

Import("env")  # noqa: F821  (fornecido pelo PlatformIO)


def merge_bin(source, target, env):
    build = env.subst("$BUILD_DIR")
    out = os.path.join(build, "firmware.merged.bin")
    parts = [
        ("0x0", os.path.join(build, "bootloader.bin")),
        ("0x8000", os.path.join(build, "partitions.bin")),
        ("0x10000", os.path.join(build, "firmware.bin")),
    ]
    uploader = env.subst("$UPLOADER")
    if uploader.endswith(".py"):
        base = '"%s" "%s"' % (env.subst("$PYTHONEXE"), uploader)
    else:
        base = '"%s"' % uploader
    args = " ".join('%s "%s"' % (addr, path) for addr, path in parts)
    cmd = '%s --chip esp32c3 merge-bin -o "%s" --flash-mode dio --flash-size 4MB %s' % (base, out, args)
    print("[merge_bin] a criar", out)
    env.Execute(cmd)


env.AddPostAction("$BUILD_DIR/${PROGNAME}.bin", merge_bin)  # noqa: F821
