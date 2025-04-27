import subprocess


def enable_widgets():
    subprocess.check_call([
        "jupyter", "nbextension", "enable",
        "--py", "widgetsnbextension", "--sys-prefix"
    ])
