import type { ReviewedRepository } from './reviewed-repositories.js'

// Reviewed static data; tuple fields are named in reviewed-repositories.ts.
// prettier-ignore
export const REVIEWED_REPOSITORIES_A: readonly ReviewedRepository[] = [
  {
    repository: "nautechsystems/nautilus_trader", defaultBranch: "develop",
    branchObservedAt: "2026-12-03T07:46:17.258384+00:00", defaultCommit: "cf778849f1e0c5ec232f710adfb9570ead211c17",
    snapshots: [
      {
        commit: "27a8e54e7ac3c57d6cbf8891f0283dfbaee97317", labels: ["runtime_1.231.0"],
        defaultSourcePath: "nautilus_trader/adapters/bybit/factories.py", defaultReadmePath: "README.md",
        versions: [
          ["declared_source_version", "1.231.0", "pyproject.toml", "5dbc4591408bd65f7b35c2274348a7a02ff7b034a15f46d5f8628d3c8fbafa36"],
          ["observed_upstream_tag", "v1.231.0", null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE", "ee907919ec88c9c017b1f8b608db20960b6598aefcc4fe58820bde955d65ed3c", 7651, "root_license", ["LGPL-v3-text"]],
          ["core_source", "nautilus_trader/adapters/bybit/factories.py", "b01cff9d819ae3deb7488e495b8cf0aba8efd702a201f4423950cfb797fa4681", 9602, null, []],
          ["dependency_metadata", "pyproject.toml", "5dbc4591408bd65f7b35c2274348a7a02ff7b034a15f46d5f8628d3c8fbafa36", 15841, null, []],
          ["repository_readme", "README.md", "b772b1880de5c2073e0ba22611c6033d09c53389715392686ed4e9e8649093ba", 36719, null, []],
        ],
      },
      {
        commit: "ee28bfe123738d379166b123f1e142e8697c4bfb", labels: ["research_2x"],
        defaultSourcePath: "crates/adapters/bybit/src/execution.rs", defaultReadmePath: "README.md",
        versions: [
          ["declared_source_version", "2.0.0", "python/pyproject.toml", "406ba03753d1f628af405bee4c3a722a98275d5a84132cf594ea70524b782aef"],
        ],
        files: [
          ["license_or_notice", "LICENSE", "ee907919ec88c9c017b1f8b608db20960b6598aefcc4fe58820bde955d65ed3c", 7651, "root_license", ["LGPL-v3-text"]],
          ["core_source", "crates/adapters/bybit/src/execution.rs", "3da338f5c11b81454281bf3a4eee2f30d0c7b244e825b3dd7035de188c5d6bef", 256740, null, []],
          ["dependency_metadata", "python/pyproject.toml", "406ba03753d1f628af405bee4c3a722a98275d5a84132cf594ea70524b782aef", 13410, null, []],
          ["repository_readme", "README.md", "4d2338d78daea279f51d3e8d6e42bd954ca5964b6fbe4c88822300d84d1184fb", 40016, null, []],
        ],
      },
      {
        commit: "cf778849f1e0c5ec232f710adfb9570ead211c17", labels: ["current_default_branch"],
        defaultSourcePath: "crates/adapters/bybit/src/execution.rs", defaultReadmePath: "README.md",
        versions: [
          ["declared_source_version", "2.0.0rc11", "python/pyproject.toml", "0c7b270c18e5739fd119ead233192b19123be2fb2cfa2897b662705454fdc717"],
        ],
        files: [
          ["license_or_notice", "LICENSE", "ee907919ec88c9c017b1f8b608db20960b6598aefcc4fe58820bde955d65ed3c", 7651, "root_license", ["LGPL-v3-text"]],
          ["core_source", "crates/adapters/bybit/src/execution.rs", "2b241c6e54e05a5438dfbb3f8a1738fb3f763e33a9ebe96d899b28d64fdc6f1b", 353796, null, []],
          ["dependency_metadata", "python/pyproject.toml", "0c7b270c18e5739fd119ead233192b19123be2fb2cfa2897b662705454fdc717", 13133, null, []],
          ["repository_readme", "README.md", "0994e3731bb4077d625d65ee479bbae5d88d1b3b5d41916fe665dab97e087196", 40553, null, []],
        ],
      },
    ],
  },
  {
    repository: "bybit-exchange/pybit", defaultBranch: "master",
    branchObservedAt: "2026-12-03T07:46:17.260430+00:00", defaultCommit: "9253a5cc4dde67293bd19da99c750edf4f769a1d",
    snapshots: [
      {
        commit: "826a5fe13ab1b38d67beb141bc0bf709b8873d16", labels: ["initial_review_2026_11_17"],
        defaultSourcePath: "pybit/_http_manager.py", defaultReadmePath: "README.md",
        versions: [
          ["fixed_commit_only", null, null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE", "c3ac935ad4182c8ee43ef2fdf6b113c7a907aab63e962575a6b97ce63ec2b247", 1217, "root_license", ["MIT-permission-text"]],
          ["core_source", "pybit/_http_manager.py", "057bcdf3f4f65c532d42be2d017569b79254d80fb779520044051486d8c45e88", 19849, null, []],
          ["core_source", "pybit/_websocket_stream.py", "9dcf32cd5f5644e98438d527b8154c190c8a00917d9b726cd080683d8139cd6c", 19930, null, []],
          ["dependency_metadata", "setup.py", "3cd0911c7c450c660d7a2438157f2242b88478639dfccb262034532cadf0db49", 1118, null, []],
          ["repository_readme", "README.md", "f8a0a19b40c0021036245737a2772a50c8add0c0803673ea8487fbe407a684e4", 7151, null, []],
        ],
      },
      {
        commit: "2750a27279045c91e56f84b689c9f0f930a40efd", labels: ["review_2026_11_24"],
        defaultSourcePath: "pybit/_http_manager.py", defaultReadmePath: "README.md",
        versions: [
          ["fixed_commit_only", null, null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE", "c3ac935ad4182c8ee43ef2fdf6b113c7a907aab63e962575a6b97ce63ec2b247", 1217, "root_license", ["MIT-permission-text"]],
          ["core_source", "pybit/_http_manager.py", "057bcdf3f4f65c532d42be2d017569b79254d80fb779520044051486d8c45e88", 19849, null, []],
          ["core_source", "pybit/_websocket_stream.py", "9dcf32cd5f5644e98438d527b8154c190c8a00917d9b726cd080683d8139cd6c", 19930, null, []],
          ["dependency_metadata", "setup.py", "3cd0911c7c450c660d7a2438157f2242b88478639dfccb262034532cadf0db49", 1118, null, []],
          ["repository_readme", "README.md", "f8a0a19b40c0021036245737a2772a50c8add0c0803673ea8487fbe407a684e4", 7151, null, []],
        ],
      },
      {
        commit: "9253a5cc4dde67293bd19da99c750edf4f769a1d", labels: ["current_default_branch"],
        defaultSourcePath: "pybit/_http_manager.py", defaultReadmePath: "README.md",
        versions: [
          ["fixed_commit_only", null, null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE", "c3ac935ad4182c8ee43ef2fdf6b113c7a907aab63e962575a6b97ce63ec2b247", 1217, "root_license", ["MIT-permission-text"]],
          ["core_source", "pybit/_http_manager.py", "057bcdf3f4f65c532d42be2d017569b79254d80fb779520044051486d8c45e88", 19849, null, []],
          ["core_source", "pybit/_websocket_stream.py", "9dcf32cd5f5644e98438d527b8154c190c8a00917d9b726cd080683d8139cd6c", 19930, null, []],
          ["dependency_metadata", "setup.py", "3cd0911c7c450c660d7a2438157f2242b88478639dfccb262034532cadf0db49", 1118, null, []],
          ["repository_readme", "README.md", "f8a0a19b40c0021036245737a2772a50c8add0c0803673ea8487fbe407a684e4", 7151, null, []],
        ],
      },
    ],
  },
  {
    repository: "hummingbot/hummingbot", defaultBranch: "master",
    branchObservedAt: "2026-12-03T07:46:17.260542+00:00", defaultCommit: "3351adad0a09f6a57a202219d3e52fe794672421",
    snapshots: [
      {
        commit: "9af100d6822da7d2d0291a906c730ef172284ee2", labels: ["initial_review_2026_11_17"],
        defaultSourcePath: "hummingbot/strategy_v2/executors/grid_executor/grid_executor.py", defaultReadmePath: "README.md",
        versions: [
          ["fixed_commit_only", null, null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE", "f0dd03c14db3dfbce03c166645f88fda96599ad1a5d217fddb49134de8c72a29", 11352, "root_license", ["Apache-2.0-text"]],
          ["core_source", "hummingbot/strategy_v2/executors/grid_executor/grid_executor.py", "db4c0eebc2bc4f011691357f13fad8706cf461ad0b45d8e2b4e71ddd78fa0240", 48358, null, []],
          ["core_source", "hummingbot/connector/derivative/bybit_perpetual/bybit_perpetual_derivative.py", "3f8e03dba4284447d51f8f47fd0d2e839c93e273c7f5e7927dfbea1b81218a45", 41662, null, []],
          ["dependency_metadata", "setup.py", "ba4c5760e8ece5993a2e9bfc5d4381318b142674208bc65fc5a0649d209f6c6a", 5099, null, []],
          ["repository_readme", "README.md", "179e404ee85129a0b714d234246b0b9c13345f1ce19f50dd065e8c83af28c1c7", 16992, null, []],
        ],
      },
      {
        commit: "3351adad0a09f6a57a202219d3e52fe794672421", labels: ["review_2026_11_29", "current_default_branch"],
        defaultSourcePath: "hummingbot/strategy_v2/executors/grid_executor/grid_executor.py", defaultReadmePath: "README.md",
        versions: [
          ["fixed_commit_only", null, null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE", "f0dd03c14db3dfbce03c166645f88fda96599ad1a5d217fddb49134de8c72a29", 11352, "root_license", ["Apache-2.0-text"]],
          ["core_source", "hummingbot/strategy_v2/executors/grid_executor/grid_executor.py", "db4c0eebc2bc4f011691357f13fad8706cf461ad0b45d8e2b4e71ddd78fa0240", 48358, null, []],
          ["core_source", "hummingbot/connector/derivative/bybit_perpetual/bybit_perpetual_derivative.py", "3f8e03dba4284447d51f8f47fd0d2e839c93e273c7f5e7927dfbea1b81218a45", 41662, null, []],
          ["dependency_metadata", "setup.py", "5ba81093b7eee5e2c024e1bb6a7fc6700a05de3929af1c2f75efa0103e7e2514", 5099, null, []],
          ["repository_readme", "README.md", "179e404ee85129a0b714d234246b0b9c13345f1ce19f50dd065e8c83af28c1c7", 16992, null, []],
        ],
      },
    ],
  },
  {
    repository: "TauricResearch/TradingAgents", defaultBranch: "main",
    branchObservedAt: "2026-12-03T07:46:17.261951+00:00", defaultCommit: "121265d18d467ac717f7af99cb0d669c15d2e73c",
    snapshots: [
      {
        commit: "9fa1196fffbcfd9de5146d2dd2869df84ab99838", labels: ["python_graph_review"],
        defaultSourcePath: "tradingagents/graph/setup.py", defaultReadmePath: "README.md",
        versions: [
          ["fixed_commit_only", null, null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE", "c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4", 11357, "root_license", ["Apache-2.0-text"]],
          ["core_source", "tradingagents/graph/setup.py", "a2790ebd549ff082e114b43201997ac29b7e58d00e643536d4ced8e949c855be", 7969, null, []],
          ["dependency_metadata", "pyproject.toml", "670cd3552c10b5dbb2ea4c420336c7b58af455c27b1a65599727ecbefb4f375c", 2477, null, []],
          ["repository_readme", "README.md", "cffed7f3d8189cc02a128eabf6fbf07b29d069e5817d8848dae03c16e39f802e", 27379, null, []],
        ],
      },
      {
        commit: "121265d18d467ac717f7af99cb0d669c15d2e73c", labels: ["skills_1.0.1_review", "current_default_branch"],
        defaultSourcePath: "specs/skills/thesis-review/SKILL.md", defaultReadmePath: "README.md",
        versions: [
          ["declared_source_version", "1.0.1", "package.json", "1d8b2011749e2ed4a37f7df670be8449407c4677ccaf78bcd9d9e08a8c9d7665"],
        ],
        files: [
          ["license_or_notice", "LICENSE", "c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4", 11357, "root_license", ["Apache-2.0-text"]],
          ["core_source", "src/agents/skill-file.ts", "0e237263441c0be09269d5bbbcfeca2c41770765ca1b397c5e0115ba136f39e0", 6489, null, []],
          ["core_source", "specs/skills/thesis-review/SKILL.md", "b2f90c83bcd85eb641fe7ffda88d77a4d6d93b6ecd7db5f7309c007150bec114", 1576, null, []],
          ["dependency_metadata", "package.json", "1d8b2011749e2ed4a37f7df670be8449407c4677ccaf78bcd9d9e08a8c9d7665", 1521, null, []],
          ["license_or_notice", "licenses/OFL-EncodeSansExpanded.txt", "cc8c0c3e81cf543e190f128b83ba7c30959f15865c14dd972fca4917faeceec1", 4502, "font_asset", ["OFL-font-license"]],
          ["license_or_notice", "licenses/OFL-JetBrainsMono.txt", "30f0c136e3c88e422d0791acd97238870f9054a9729bc34cf2ff0d4ed8cac4ad", 4399, "font_asset", ["OFL-font-license"]],
          ["repository_readme", "README.md", "1ae11b5eaeae71acf7d6420c9df265daacaeb450a2ebad843adc033e05582554", 7124, null, []],
        ],
      },
    ],
  },
  {
    repository: "microsoft/RD-Agent", defaultBranch: "main",
    branchObservedAt: "2026-12-03T07:46:20.044991+00:00", defaultCommit: "484776c211e4fbbeef03e0ec00d6bbee7362a4f4",
    snapshots: [
      {
        commit: "484776c211e4fbbeef03e0ec00d6bbee7362a4f4", labels: ["review_2026_11_23", "current_default_branch"],
        defaultSourcePath: "rdagent/app/qlib_rd_loop/quant.py", defaultReadmePath: "README.md",
        versions: [
          ["fixed_commit_only", null, null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE", "c2cfccb812fe482101a8f04597dfc5a9991a6b2748266c47ac91b6a5aae15383", 1141, "root_license", ["MIT-permission-text"]],
          ["core_source", "rdagent/app/qlib_rd_loop/quant.py", "f3e4d2f2bb74b12578860386ec96fc0d0c6f628105109a4d0db7091f254dbb2a", 6856, null, []],
          ["dependency_metadata", "pyproject.toml", "e77338c6f024c70adfeab8518227774fa5ecd14b421eba139d2c20f6148b3352", 2651, null, []],
          ["repository_readme", "README.md", "b68ff14551944e1821023ae54a090fc0aabaad58170165cc9c17c6e0e7290c13", 41910, null, []],
        ],
      },
    ],
  },
  {
    repository: "microsoft/qlib", defaultBranch: "main",
    branchObservedAt: "2026-12-03T07:46:20.351946+00:00", defaultCommit: "54355232463878d2eebb91fe0ee5fa7fa1f5976c",
    snapshots: [
      {
        commit: "54355232463878d2eebb91fe0ee5fa7fa1f5976c", labels: ["factor_review", "current_default_branch"],
        defaultSourcePath: "qlib/contrib/data/loader.py", defaultReadmePath: "README.md",
        versions: [
          ["fixed_commit_only", null, null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE", "c2cfccb812fe482101a8f04597dfc5a9991a6b2748266c47ac91b6a5aae15383", 1141, "root_license", ["MIT-permission-text"]],
          ["core_source", "qlib/contrib/data/loader.py", "814b7f7ab3d418ae3c87ce352220080b239eba2670eac9e38376b794be4075cb", 16080, null, []],
          ["dependency_metadata", "pyproject.toml", "c47849f143278fef2c114513ca123c6100f007947cdf051928e734985f35a4e9", 3861, null, []],
          ["dependency_metadata", "setup.py", "d4c91c0c581513eb23832e0491a3fd78be635bfa94bd690f4d47ed9b5eafc1b2", 509, null, []],
          ["core_source", "qlib/contrib/model/linear.py", "9a846b5733dcdf69c24d330bbde50f0922eb422322dae8e5771abce56afd7e55", 4240, null, []],
          ["repository_readme", "README.md", "e9f7cc8eeb60e3fe3784ec496e350ecb584157c3240cda0651c20acb26fd9037", 44277, null, []],
        ],
      },
      {
        commit: "da920b7f954f48ab1bb64117c976710de198373e", labels: ["optional_pyqlib_0.9.7"],
        defaultSourcePath: "qlib/contrib/data/loader.py", defaultReadmePath: "README.md",
        versions: [
          ["observed_upstream_tag", "v0.9.7", null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE", "c2cfccb812fe482101a8f04597dfc5a9991a6b2748266c47ac91b6a5aae15383", 1141, "root_license", ["MIT-permission-text"]],
          ["core_source", "qlib/contrib/data/loader.py", "814b7f7ab3d418ae3c87ce352220080b239eba2670eac9e38376b794be4075cb", 16080, null, []],
          ["dependency_metadata", "pyproject.toml", "5d12ebed231200fcfcd29df06cad9fc8732b48697549c62fbee77851d662274a", 2882, null, []],
          ["dependency_metadata", "setup.py", "84c97054351391c37bb305024ca97e5be9c6bf94f18cecdafbb9c32330a8e7c1", 1029, null, []],
          ["core_source", "qlib/contrib/model/linear.py", "9a846b5733dcdf69c24d330bbde50f0922eb422322dae8e5771abce56afd7e55", 4240, null, []],
          ["repository_readme", "README.md", "1e1ba2396ef1143cb345cd95bab9a01956de1b0263c3c6f35e0263039abbe7c6", 43132, null, []],
        ],
      },
    ],
  },
  {
    repository: "freqtrade/freqtrade", defaultBranch: "develop",
    branchObservedAt: "2026-12-03T07:46:20.888362+00:00", defaultCommit: "acd2f96ef87d3759841b02168487a33fcb1e70ba",
    snapshots: [
      {
        commit: "384ce69a1565e16227bb67454162286a8205685a", labels: ["initial_review_2026_11_17"],
        defaultSourcePath: "freqtrade/main.py", defaultReadmePath: "README.md",
        versions: [
          ["fixed_commit_only", null, null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE", "589ed823e9a84c56feb95ac58e7cf384626b9cbf4fda2a907bc36e103de1bad2", 35141, "root_license", ["GPL-v3-text"]],
          ["core_source", "freqtrade/freqai/data_kitchen.py", "48484c3a2754d50d352abb000e81cffc62c285e0bed07319a0684a616cc01811", 44698, null, []],
          ["core_source", "freqtrade/freqai/prediction_models/LightGBMRegressor.py", "aa3a3e7cb6b2c0be75c8266650efc7997496b49bebe1ec3ae661e578378880cf", 2278, null, []],
          ["dependency_metadata", "pyproject.toml", "4a33f0d8a613e19e33a74f968a68ed452064972f6339a8a3b9ff941c708cda85", 8744, null, []],
          ["core_source", "freqtrade/main.py", "579926738cc82772dd849316ca43fdbaa7bcb2844ef3570e5d1b82dceeb0fcd8", 2556, null, []],
          ["core_source", "freqtrade/freqtradebot.py", "fccf601681620af409b6d5e76b0fb1cf60fd99b10f8661c3c95d68a7cc9b463f", 122532, null, []],
          ["repository_readme", "README.md", "119d586166ae397b05f9763caf7f90e2d27792f90c8455c04ac3455e14a40d89", 12770, null, []],
        ],
      },
      {
        commit: "e7408a6d17cd8ef4d96165540d14f7fe90d07bca", labels: ["review_2026_11_29"],
        defaultSourcePath: "freqtrade/main.py", defaultReadmePath: "README.md",
        versions: [
          ["fixed_commit_only", null, null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE", "589ed823e9a84c56feb95ac58e7cf384626b9cbf4fda2a907bc36e103de1bad2", 35141, "root_license", ["GPL-v3-text"]],
          ["core_source", "freqtrade/freqai/data_kitchen.py", "48484c3a2754d50d352abb000e81cffc62c285e0bed07319a0684a616cc01811", 44698, null, []],
          ["core_source", "freqtrade/freqai/prediction_models/LightGBMRegressor.py", "aa3a3e7cb6b2c0be75c8266650efc7997496b49bebe1ec3ae661e578378880cf", 2278, null, []],
          ["dependency_metadata", "pyproject.toml", "4a33f0d8a613e19e33a74f968a68ed452064972f6339a8a3b9ff941c708cda85", 8744, null, []],
          ["core_source", "freqtrade/main.py", "579926738cc82772dd849316ca43fdbaa7bcb2844ef3570e5d1b82dceeb0fcd8", 2556, null, []],
          ["core_source", "freqtrade/freqtradebot.py", "fccf601681620af409b6d5e76b0fb1cf60fd99b10f8661c3c95d68a7cc9b463f", 122532, null, []],
          ["repository_readme", "README.md", "119d586166ae397b05f9763caf7f90e2d27792f90c8455c04ac3455e14a40d89", 12770, null, []],
        ],
      },
      {
        commit: "acd2f96ef87d3759841b02168487a33fcb1e70ba", labels: ["current_default_branch"],
        defaultSourcePath: "freqtrade/main.py", defaultReadmePath: "README.md",
        versions: [
          ["fixed_commit_only", null, null, null],
        ],
        files: [
          ["license_or_notice", "LICENSE", "589ed823e9a84c56feb95ac58e7cf384626b9cbf4fda2a907bc36e103de1bad2", 35141, "root_license", ["GPL-v3-text"]],
          ["core_source", "freqtrade/freqai/data_kitchen.py", "48484c3a2754d50d352abb000e81cffc62c285e0bed07319a0684a616cc01811", 44698, null, []],
          ["core_source", "freqtrade/freqai/prediction_models/LightGBMRegressor.py", "aa3a3e7cb6b2c0be75c8266650efc7997496b49bebe1ec3ae661e578378880cf", 2278, null, []],
          ["dependency_metadata", "pyproject.toml", "4a33f0d8a613e19e33a74f968a68ed452064972f6339a8a3b9ff941c708cda85", 8744, null, []],
          ["core_source", "freqtrade/main.py", "579926738cc82772dd849316ca43fdbaa7bcb2844ef3570e5d1b82dceeb0fcd8", 2556, null, []],
          ["core_source", "freqtrade/freqtradebot.py", "fccf601681620af409b6d5e76b0fb1cf60fd99b10f8661c3c95d68a7cc9b463f", 122532, null, []],
          ["repository_readme", "README.md", "119d586166ae397b05f9763caf7f90e2d27792f90c8455c04ac3455e14a40d89", 12770, null, []],
        ],
      },
    ],
  },
]
