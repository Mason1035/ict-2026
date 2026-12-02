"""Run the pinned SDK script. Its Click compatibility layer leaks Exit(0) on --help."""
import runpy
import sys
from click.exceptions import Exit

sdk_script, *arguments = sys.argv[1:]
sys.argv = [sdk_script, *arguments]
try:
    runpy.run_path(sdk_script, run_name='__main__')
except Exit as exc:
    if arguments == ['--help'] and exc.exit_code == 0:
        sys.exit(0)
    raise
