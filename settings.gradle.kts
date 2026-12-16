pluginManagement {
    providers.gradleProperty("nanofaasPluginDir").orElse(providers.environmentVariable("NANOFAAS_PLUGIN_DIR"))
        .orNull?.let { includeBuild(it) }
}

plugins {
    if (providers.gradleProperty("nanofaasPluginDir").orElse(providers.environmentVariable("NANOFAAS_PLUGIN_DIR")).isPresent) {
        id("io.github.nanofaas.build")
    } else if (!providers.gradleProperty("nanofaasPluginVersion").get().endsWith("-SNAPSHOT")) {
        id("io.github.nanofaas.build") version providers.gradleProperty("nanofaasPluginVersion").get()
    }
}

rootProject.name = "nanofaas-functions"
