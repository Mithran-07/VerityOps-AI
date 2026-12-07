"""Bundled immutable configuration; prose is never evaluated as authority."""
from .schemas import Policy, Manifest, Skill, Capability, TOOLS, digest, ARGUMENTS

GUIDANCE = 'Read the assigned synthetic lead. Propose a quote. Submission needs exact-action approval.'

def defaults():
    policy = Policy(agent_grants={'sales-agent': list(TOOLS)})
    manifest = Manifest(capabilities=[Capability(tool_id=x) for x in TOOLS], skills=[Skill(
        description='Prepare a synthetic sales quote', instruction_digest=digest({'guidance': GUIDANCE}))])
    return policy, manifest

def snapshots(policy, manifest):
    if manifest.skills[0].instruction_digest != digest({'guidance': GUIDANCE}):
        raise ValueError('skill digest mismatch')
    rows = [('manifest', manifest.manifest_version, manifest.model_dump()),
            ('skill', 'prepare-sales-quote:v1', {'schema_version': 1, 'guidance': GUIDANCE})]
    rows += [('tool_schema', f'{tool}:v1', schema.model_json_schema()) for tool, schema in ARGUMENTS.items()]
    return rows
