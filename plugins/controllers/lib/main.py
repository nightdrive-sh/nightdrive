"""bin/controllers' start: python3 -I doesn't look for modules beside the script, so it says where they are"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import cli  # noqa: E402

sys.exit(cli.main(sys.argv[1:]))
