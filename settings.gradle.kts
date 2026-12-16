pluginManagement {
    providers.gradleProperty("nanofaasPluginDir").orElse(providers.environmentVariable("NANOFAAS_PLUGIN_DIR"))
        .orNull?.let { includeBuild(it) }
}

plugins {
    if (providers.gradleProperty("nanofaasPluginDir").isPresent || providers.environmentVariable("NANOFAAS_PLUGIN_DIR").isPresent) {
        id("io.github.nanofaas.build")
    }
}

rootProject.name = "nanofaas-functions"
