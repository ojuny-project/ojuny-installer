import io.calamares.core

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Rectangle {
    width: parent.width
    height: parent.height
    color: "#2d353b"

    function repoName(url) {
        if (!url)
            return ""
        var trimmed = String(url).replace(/\/+$/, "")
        var name = trimmed.substring(trimmed.lastIndexOf("/") + 1)
        var colon = name.lastIndexOf(":")
        if (colon >= 0)
            name = name.substring(colon + 1)
        if (name.slice(-4) === ".git")
            name = name.slice(0, -4)
        return name
    }

    function templateMode() {
        return Global.value("ojuny_template_mode") || "bundled"
    }

    function templateLine() {
        if (templateMode() === "custom") {
            var customName = repoName(Global.value("ojuny_template_url"))
            return customName || qsTr("custom repository")
        }
        return qsTr("Bundled Ojuny template")
    }

    function repositoryLine() {
        if (templateMode() === "custom") {
            var customName = repoName(Global.value("ojuny_template_url"))
            return customName || qsTr("custom repository")
        }
        var originName = repoName(Global.value("ojuny_origin_url"))
        return originName || qsTr("No origin, configuration stays local")
    }

    function hostLine() {
        return Global.value("hostname") || qsTr("not set")
    }

    function bootLine() {
        if (Global.value("firmwareType") !== "bios")
            return qsTr("systemd-boot on the EFI system partition")
        return qsTr("GRUB on the selected disk")
    }

    function diskLine() {
        var partitions = Global.value("partitions") || []
        for (var index = 0; index < partitions.length; index++) {
            if (partitions[index].mountPoint === "/" && partitions[index].device)
                return partitions[index].device
        }
        var loader = Global.value("bootLoader")
        if (loader && loader.installPath)
            return loader.installPath
        return qsTr("the disk selected on the partition page")
    }

    function homeLine() {
        var mode = Global.value("ojuny_home_mode") || "none"
        var encrypted = Global.value("ojuny_home_encrypt") === true
        if (mode === "none")
            return qsTr("No separate home drive")
        if (mode === "existing")
            return qsTr("Existing partition ") + (Global.value("ojuny_home_partition") || qsTr("not set"))
                + (encrypted ? qsTr(" (LUKS)") : "")
        var filesystem = Global.value("ojuny_home_filesystem") || "ext4"
        return qsTr("Reformat ") + (Global.value("ojuny_home_device") || qsTr("not set"))
            + " (" + filesystem + (encrypted ? qsTr(", LUKS") : "") + ")"
    }

    function buildSummary() {
        var account = Global.value("username") || Global.value("fullname") || qsTr("not set")
        return qsTr("Review the choices below before installing. This page is read-only; use Back to change anything.") + "\n\n"
            + qsTr("Account: ") + account + "\n"
            + qsTr("Hostname: ") + hostLine() + "\n"
            + qsTr("Bootloader: ") + bootLine() + "\n"
            + qsTr("Disk: ") + diskLine() + "\n"
            + qsTr("Home: ") + homeLine() + "\n"
            + qsTr("Template: ") + templateLine() + "\n"
            + qsTr("Repository: ") + repositoryLine()
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 24
        spacing: Kirigami.Units.largeSpacing

        Text {
            id: summaryText
            Layout.fillWidth: true
            color: "#d3c6aa"
            wrapMode: Text.WordWrap
            font.pixelSize: 16
            text: buildSummary()
        }
    }

    Timer {
        interval: 500
        running: true
        repeat: true
        onTriggered: summaryText.text = buildSummary()
    }

    Component.onCompleted: summaryText.text = buildSummary()
}
