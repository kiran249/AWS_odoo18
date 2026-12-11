def post_init_hook(env):
    """Create the TBIP removal profiles for the models installed right now."""
    env["tbip.remove.data.profile"]._tbip_load_presets()
