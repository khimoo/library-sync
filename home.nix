package:
{ config, lib, pkgs, ... }:
let
  cfg = config.services.library-sync;
  roots = { library = { inherit (cfg) directory repository inkMerger gitExtensions; }; } // cfg.collections;
  env = root: {
    LIBRARY_GIT_EXTENSIONS = lib.concatStringsSep " " root.gitExtensions;
    LIBRARY_ROOT = root.directory;
    LIBRARY_NODE = cfg.node;
    LIBRARY_REPOSITORY = root.repository;
    LIBRARY_PASSWORD_FILE = cfg.passwordFile;
    LIBRARY_INK_MERGER = if root.inkMerger == null then "" else root.inkMerger;
  };
  options = {
    gitExtensions = lib.mkOption { type = lib.types.listOf (lib.types.strMatching "[.][A-Za-z0-9]+"); default = []; };
    directory = lib.mkOption { type = lib.types.strMatching "/.+"; };
    repository = lib.mkOption { type = lib.types.str; };
    inkMerger = lib.mkOption { type = lib.types.nullOr (lib.types.strMatching "/.+"); default = null; };
  };
  service = root: action: {
    Service = {
      Type = "oneshot";
      UMask = "0077";
      Environment = lib.mapAttrsToList (name: value:
        builtins.replaceStrings [ "%" ] [ "%%" ] (builtins.toJSON "${name}=${value}")) (env root);
      ExecStart = "${lib.getExe package} ${action}";
      TimeoutStartSec = "1h";
    };
  };
  units = name: root: {
    services."${name}-sync" = service root "sync";
    services."${name}-backup" = service root "backup";
    timers = lib.optionalAttrs cfg.autoSync {
      "${name}-sync" = {
        Timer = { OnActiveSec = "30s"; OnUnitInactiveSec = "5min"; };
        Install.WantedBy = [ "timers.target" ];
      };
    } // lib.optionalAttrs cfg.dailyBackup {
      "${name}-backup" = {
        Timer = { OnCalendar = "daily"; Persistent = true; };
        Install.WantedBy = [ "timers.target" ];
      };
    };
  };
  directories = map (root: root.directory) (lib.attrValues roots);
  disjoint = lib.all (a: lib.all (b: a == b || !(lib.hasPrefix "${a}/" b)) directories) directories;
  distinct = key: let values = map (root: root.${key}) (lib.attrValues roots);
    in lib.length values == lib.length (lib.unique values);
in {
  options.services.library-sync = options // {
    enable = lib.mkEnableOption "Library synchronization";
    node = lib.mkOption { type = lib.types.strMatching "[A-Za-z0-9_-]+"; };
    passwordFile = lib.mkOption { type = lib.types.externalPath; };
    collections = lib.mkOption {
      type = lib.types.attrsOf (lib.types.submodule { inherit options; });
      default = {};
    };
    autoSync = lib.mkEnableOption "periodic Library synchronization";
    dailyBackup = lib.mkEnableOption "daily Library backups";
  };
  config = lib.mkIf cfg.enable {
    assertions = [{
      assertion = !(cfg.collections ? library)
        && lib.all (name: builtins.match "[a-z][a-z0-9-]*" name != null) (lib.attrNames roots)
        && disjoint && distinct "repository" && distinct "directory";
      message = "Use separate directories and repositories with unique lowercase collection names other than library.";
    }];
    home.packages = [ package ] ++ lib.mapAttrsToList (name: root:
      pkgs.writeShellScriptBin "${name}-sync" ''
        ${lib.toShellVars (env root)}
        export LIBRARY_GIT_EXTENSIONS LIBRARY_ROOT LIBRARY_NODE LIBRARY_REPOSITORY LIBRARY_PASSWORD_FILE LIBRARY_INK_MERGER
        exec ${lib.getExe package} "$@"
      '') cfg.collections;
    home.sessionVariables = lib.mapAttrs (_: lib.escape [ "\\" "\"" "$" "`" ]) (env cfg);
    systemd.user.services = lib.foldl' (a: b: a // b) {} (lib.mapAttrsToList (n: r: (units n r).services) roots);
    systemd.user.timers = lib.foldl' (a: b: a // b) {} (lib.mapAttrsToList (n: r: (units n r).timers) roots);
  };
}
