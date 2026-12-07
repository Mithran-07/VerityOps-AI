"""Explicit offline initialization or a single loopback-only operator server."""
import argparse
from .core import Core
from .schemas import Settings


def main():
    p = argparse.ArgumentParser()
    p.add_argument('command', choices=['init-db','serve'])
    p.add_argument('--database', required=True)
    p.add_argument('--agent',action='store_true',help='Use the local Ollama/LangGraph Sales Agent')
    p.add_argument('--dev-ui',action='store_true',help='Use the exact local frontend development origin on port 5173')
    args = p.parse_args()
    settings=Settings(database_path=args.database)
    if args.command=='init-db':
        core=Core(settings)
        core.initialize()
        print('Synthetic database initialized. No tools executed.')
    else:
        import os
        import uvicorn
        from .operator_api import create_operator_app
        from .auth import OperatorSettings
        from .errors import CoreError
        from .telemetry import Telemetry, TelemetryConfig
        try:
            operator=OperatorSettings(os.environ.get('VERITYOPS_OPERATOR_SECRET',''), origin='http://127.0.0.1:5173' if args.dev_ui else 'http://127.0.0.1:8000')
        except CoreError:
            p.error('VERITYOPS_OPERATOR_SECRET must contain a 32-byte random secret encoded as 64 hexadecimal characters')
        from pathlib import Path
        dashboard = Path(__file__).resolve().parents[2] / 'frontend' / 'dist'
        dashboard_dir = dashboard if dashboard.is_dir() and not args.dev_ui else None
        local_otel = os.environ.get('VERITYOPS_LOCAL_TELEMETRY') == '1'
        telemetry = Telemetry(TelemetryConfig(enabled=local_otel, export_mode='memory' if local_otel else 'disabled'))
        if args.agent:
            from .agent_coordinator import AgentCoordinator
            app=create_operator_app(settings,operator,coordinator_factory=AgentCoordinator,dashboard_dir=dashboard_dir,telemetry=telemetry)
        else:
            app=create_operator_app(settings,operator,dashboard_dir=dashboard_dir,telemetry=telemetry)
        uvicorn.run(app,host='127.0.0.1',port=8000,workers=1,access_log=False,proxy_headers=False,log_level='warning')

if __name__ == '__main__':
    main()
