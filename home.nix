package:
{ config, lib, ... }:
let
  cfg = config.services.library-sync;
  env = {
    LIBRARY_ROOT = cfg.directory;
    LIBRARY_NODE = cfg.node;
    LIBRARY_REPOSITORY = cfg.repository;
    LIBRARY_PASSWORD_FILE = cfg.passwordFile;
  } // lib.optionalAttrs (cfg.inkMerger != null) {
    LIBRARY_INK_MERGER = cfg.inkMerger;
  };
  service = action: {
    Service = {
      Type = "oneshot";
      UMask = "0077";
      Environment = lib.mapAttrsToList (name: value:
        builtins.replaceStrings [ "%" ] [ "%%" ] (builtins.toJSON "${name}=${value}")) env;
      ExecStart = "${lib.getExe package} ${action}";
      TimeoutStartSec = "1h";
    };
  };
in {
  options.services.library-sync = {
    enable = lib.mkEnableOption "Library synchronization";
    directory = lib.mkOption { type = lib.types.strMatching "/.+"; };
    node = lib.mkOption { type = lib.types.strMatching "[A-Za-z0-9_-]+"; };
    repository = lib.mkOption { type = lib.types.str; };
    passwordFile = lib.mkOption { type = lib.types.externalPath; };
    inkMerger = lib.mkOption { type = lib.types.nullOr (lib.types.strMatching "/.+"); default = null; };
    autoSync = lib.mkEnableOption "periodic Library synchronization";
    dailyBackup = lib.mkEnableOption "daily Library backups";
  };
  config = lib.mkIf cfg.enable {
    home.packages = [ package ];
    home.sessionVariables = lib.mapAttrs (_: lib.escape [ "\\" "\"" "$" "`" ]) env;
    systemd.user.services.library-sync = service "sync";
    systemd.user.services.library-backup = service "backup";
    systemd.user.timers = lib.optionalAttrs cfg.autoSync {
      library-sync = {
        Timer = { OnActiveSec = "30s"; OnUnitInactiveSec = "5min"; };
        Install.WantedBy = [ "timers.target" ];
      };
    } // lib.optionalAttrs cfg.dailyBackup {
      library-backup = {
        Timer = { OnCalendar = "daily"; Persistent = true; };
        Install.WantedBy = [ "timers.target" ];
      };
    };
  };
}
