{
  description = "Turn Cookidoo recipe links into printable PDFs";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { self, nixpkgs }:
    let
      forAllSystems =
        f:
        nixpkgs.lib.genAttrs [
          "aarch64-darwin"
          "x86_64-darwin"
          "aarch64-linux"
          "x86_64-linux"
        ] (system: f nixpkgs.legacyPackages.${system});

      deps = pkgs: {
        python = pkgs.python3.withPackages (ps: [ ps.playwright ]);
        env = {
          PLAYWRIGHT_BROWSERS_PATH = "${
            pkgs.playwright-driver.browsers.override {
              withFirefox = false;
              withWebkit = false;
              withFfmpeg = false;
            }
          }";
          PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS = "true";
        };
      };
    in
    {
      packages = forAllSystems (
        pkgs:
        let
          d = deps pkgs;
        in
        {
          default = pkgs.writeShellApplication {
            name = "cookipdf";
            runtimeEnv = d.env;
            text = ''exec ${d.python}/bin/python3 ${./cookipdf.py} "$@"'';
          };
        }
      );

      devShells = forAllSystems (
        pkgs:
        let
          d = deps pkgs;
        in
        {
          default = pkgs.mkShell (
            {
              packages = [
                d.python
                self.packages.${pkgs.stdenv.hostPlatform.system}.default
              ];
            }
            // d.env
          );
        }
      );
    };
}
