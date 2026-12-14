import io.calamares.core

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Rectangle {
    width: parent.width
    height: parent.height
    color: "#2d353b"

    property var deviceList: Global.value("ojuny_home_devices") || []
    property var diskOptions: []
    property var partitionOptions: []
    property bool reuseHome: Global.value("reuseHome") === true

    function usableDisk(device) {
        return device && device.path && !device.isRoot && !device.removable
            && device.transport !== "usb" && !device.readOnly
    }

    function diskList() {
        var result = []
        for (var index = 0; index < deviceList.length; index++) {
            if (usableDisk(deviceList[index]))
                result.push(deviceList[index])
        }
        return result
    }

    function diskLabels() {
        var disks = diskList()
        var result = []
        for (var index = 0; index < disks.length; index++) {
            var device = disks[index]
            var size = Math.round(Number(device.size || 0) / (1024 * 1024 * 1024))
            result.push(device.path + "  " + size + " GiB  " + (device.model || device.name || ""))
        }
        return result
    }

    function supportedFilesystem(value) {
        var name = String(value || "").toLowerCase()
        return name === "ext4" || name === "btrfs" || name === "xfs" || name === "f2fs"
    }

    function isLuks(value) {
        var name = String(value || "").toLowerCase()
        return name === "luks" || name === "luks2" || name === "crypto_luks"
    }

    function usablePartition(partition) {
        return supportedFilesystem(partition.fs) || isLuks(partition.fs)
    }

    function partitionList() {
        var result = []
        for (var index = 0; index < deviceList.length; index++) {
            var device = deviceList[index]
            if (!usableDisk(device))
                continue
            var partitions = device.partitions || []
            for (var partIndex = 0; partIndex < partitions.length; partIndex++) {
                var partition = partitions[partIndex]
                if (!partition.path || partition.mountPoint || !usablePartition(partition))
                    continue
                result.push(partition)
            }
        }
        return result
    }

    function partitionLabels() {
        var partitions = partitionList()
        var result = []
        for (var index = 0; index < partitions.length; index++) {
            var partition = partitions[index]
            var name = isLuks(partition.fs) ? "LUKS" : String(partition.fs || "").toUpperCase()
            var label = partition.path + "  " + name
            if (partition.label)
                label += "  " + partition.label
            result.push(label)
        }
        return result
    }

    function selectedExistingLuks() {
        var partitions = partitionList()
        var partition = partitions[partitionCombo.currentIndex]
        return partition ? isLuks(partition.fs) : false
    }

    function selectedFilesystem() {
        var partitions = partitionList()
        var partition = partitions[partitionCombo.currentIndex]
        return partition ? String(partition.fs || "") : ""
    }

    function updateSelection() {
        var mode = "none"
        if (homeEnabled.checked)
            mode = reformatButton.checked ? "reformat" : "existing"

        Global.insert("ojuny_home_mode", mode)
        if (mode === "reformat") {
            var disks = diskList()
            var device = disks[diskCombo.currentIndex]
            Global.insert("ojuny_home_device", device ? device.path : "")
            Global.insert("ojuny_home_partition", "")
            Global.insert("ojuny_home_filesystem", filesystemCombo.currentText || "ext4")
            Global.insert("ojuny_home_encrypt", encryptCheckBox.checked)
        } else if (mode === "existing") {
            var partitions = partitionList()
            var partition = partitions[partitionCombo.currentIndex]
            Global.insert("ojuny_home_device", "")
            Global.insert("ojuny_home_partition", partition ? partition.path : "")
            Global.insert("ojuny_home_filesystem", partition ? String(partition.fs || "") : "")
            Global.insert("ojuny_home_encrypt", selectedExistingLuks())
        } else {
            Global.insert("ojuny_home_device", "")
            Global.insert("ojuny_home_partition", "")
            Global.insert("ojuny_home_filesystem", "ext4")
            Global.insert("ojuny_home_encrypt", false)
            passphraseField.text = ""
        }
        Global.insert("ojuny_home_passphrase", passphraseField.text)
    }

    ColumnLayout {
        anchors.top: parent.top
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.margins: 24
        spacing: 8

        Text {
            Layout.fillWidth: true
            color: "#d3c6aa"
            wrapMode: Text.WordWrap
            text: qsTr("Optionally use a second drive for /home. The root disk keeps the system; the home drive keeps the primary user's files. Reformatting destroys the selected drive. Reusing a partition keeps its data.")
        }

        Text {
            Layout.fillWidth: true
            color: "#d3c6aa"
            wrapMode: Text.WordWrap
            text: qsTr("LUKS is optional for a reformatted home drive. An existing LUKS partition asks for its passphrase and is opened for the install. The boot passphrase is prompted by initrd. vfat and NTFS home partitions are rejected.")
        }

        Text {
            Layout.fillWidth: true
            visible: reuseHome
            color: "#e69875"
            wrapMode: Text.WordWrap
            text: qsTr("The partition page is already reusing an existing /home partition. Turn that option off before using a separate home drive.")
        }

        CheckBox {
            id: homeEnabled
            text: qsTr("Use a second drive for /home")
            enabled: !reuseHome
            palette.windowText: "#d3c6aa"
            palette.highlight: "#a7c080"
            onCheckedChanged: updateSelection()
        }

        ButtonGroup {
            id: modeGroup
        }

        RadioButton {
            id: reformatButton
            text: qsTr("Reformat the selected drive")
            enabled: homeEnabled.checked && !reuseHome
            checked: true
            ButtonGroup.group: modeGroup
            palette.windowText: "#d3c6aa"
            palette.highlight: "#a7c080"
            palette.highlightedText: "#2d353b"
            onCheckedChanged: updateSelection()
        }

        RadioButton {
            id: existingButton
            text: qsTr("Use an existing partition")
            enabled: homeEnabled.checked && !reuseHome
            ButtonGroup.group: modeGroup
            palette.windowText: "#d3c6aa"
            palette.highlight: "#a7c080"
            palette.highlightedText: "#2d353b"
            onCheckedChanged: updateSelection()
        }

        GridLayout {
            Layout.fillWidth: true
            columns: 2
            visible: homeEnabled.checked && reformatButton.checked && !reuseHome

            Label {
                text: qsTr("Drive")
                color: "#d3c6aa"
            }

            ComboBox {
                id: diskCombo
                Layout.fillWidth: true
                model: diskOptions
                onCurrentIndexChanged: updateSelection()
            }

            Label {
                text: qsTr("Filesystem")
                color: "#d3c6aa"
            }

            ComboBox {
                id: filesystemCombo
                Layout.fillWidth: true
                model: ["ext4", "btrfs", "xfs", "f2fs"]
                onCurrentTextChanged: updateSelection()
            }
        }

        GridLayout {
            Layout.fillWidth: true
            columns: 2
            visible: homeEnabled.checked && existingButton.checked && !reuseHome

            Label {
                text: qsTr("Partition")
                color: "#d3c6aa"
            }

            ComboBox {
                id: partitionCombo
                Layout.fillWidth: true
                model: partitionOptions
                onCurrentIndexChanged: updateSelection()
            }
        }

        CheckBox {
            id: encryptCheckBox
            text: qsTr("Encrypt the home drive with LUKS2")
            visible: homeEnabled.checked && reformatButton.checked && !reuseHome
            enabled: visible
            palette.windowText: "#d3c6aa"
            palette.highlight: "#a7c080"
            onCheckedChanged: updateSelection()
        }

        GridLayout {
            Layout.fillWidth: true
            columns: 2
            visible: homeEnabled.checked && !reuseHome
                && ((reformatButton.checked && encryptCheckBox.checked)
                    || existingButton.checked)

            Label {
                text: qsTr("Home passphrase")
                color: "#d3c6aa"
            }

            TextField {
                id: passphraseField
                Layout.fillWidth: true
                color: "#d3c6aa"
                echoMode: TextInput.Password
                placeholderText: qsTr("Required for LUKS /home, optional otherwise")
                background: Rectangle {
                    color: "#343f44"
                    border.color: "#475258"
                    radius: 3
                }
                onTextChanged: Global.insert("ojuny_home_passphrase", text)
            }
        }

        Text {
            Layout.fillWidth: true
            visible: homeEnabled.checked && reformatButton.checked && !reuseHome
            color: "#e69875"
            wrapMode: Text.WordWrap
            text: qsTr("The selected drive is erased and formatted before the system is installed.")
        }

        Text {
            Layout.fillWidth: true
            visible: homeEnabled.checked && reformatButton.checked && !reuseHome && diskList().length === 0
            color: "#e69875"
            wrapMode: Text.WordWrap
            text: qsTr("No eligible second disk is available. Connect an internal disk or choose an existing partition.")
        }

        Text {
            Layout.fillWidth: true
            visible: homeEnabled.checked && existingButton.checked && !reuseHome && partitionList().length === 0
            color: "#e69875"
            wrapMode: Text.WordWrap
            text: qsTr("No supported existing partition is available. Reformat a second disk instead.")
        }

        Item { Layout.fillHeight: true }
    }

    function refreshDeviceList() {
        var next = Global.value("ojuny_home_devices") || []
        if (JSON.stringify(next) === JSON.stringify(deviceList))
            return

        var disks = diskList()
        var currentDisk = disks[diskCombo.currentIndex]
        var selectedDisk = currentDisk ? currentDisk.path : ""
        var partitions = partitionList()
        var currentPartition = partitions[partitionCombo.currentIndex]
        var selectedPartition = currentPartition ? currentPartition.path : ""

        deviceList = next
        diskOptions = diskLabels()
        partitionOptions = partitionLabels()
        reuseHome = Global.value("reuseHome") === true

        var newDisks = diskList()
        for (var diskIndex = 0; diskIndex < newDisks.length; diskIndex++) {
            if (newDisks[diskIndex].path === selectedDisk) {
                diskCombo.currentIndex = diskIndex
                break
            }
        }
        var newPartitions = partitionList()
        for (var partIndex = 0; partIndex < newPartitions.length; partIndex++) {
            if (newPartitions[partIndex].path === selectedPartition) {
                partitionCombo.currentIndex = partIndex
                break
            }
        }
        if (diskCombo.count > 0 && diskCombo.currentIndex < 0)
            diskCombo.currentIndex = 0
        if (partitionCombo.count > 0 && partitionCombo.currentIndex < 0)
            partitionCombo.currentIndex = 0
        updateSelection()
    }

    Timer {
        interval: 500
        running: true
        repeat: true
        onTriggered: refreshDeviceList()
    }

    Component.onCompleted: {
        deviceList = Global.value("ojuny_home_devices") || []
        diskOptions = diskLabels()
        partitionOptions = partitionLabels()
        var mode = Global.value("ojuny_home_mode") || "none"
        var enabled = mode !== "none"
        homeEnabled.checked = enabled
        reformatButton.checked = mode !== "existing"
        existingButton.checked = mode === "existing"
        encryptCheckBox.checked = Global.value("ojuny_home_encrypt") === true

        var disk = Global.value("ojuny_home_device") || ""
        var disks = diskList()
        for (var index = 0; index < disks.length; index++) {
            if (disks[index].path === disk) {
                diskCombo.currentIndex = index
                break
            }
        }

        var partition = Global.value("ojuny_home_partition") || ""
        var partitions = partitionList()
        for (var partIndex = 0; partIndex < partitions.length; partIndex++) {
            if (partitions[partIndex].path === partition) {
                partitionCombo.currentIndex = partIndex
                break
            }
        }

        var filesystem = Global.value("ojuny_home_filesystem") || "ext4"
        for (var fsIndex = 0; fsIndex < filesystemCombo.count; fsIndex++) {
            if (filesystemCombo.textAt(fsIndex) === filesystem) {
                filesystemCombo.currentIndex = fsIndex
                break
            }
        }

        passphraseField.text = Global.value("ojuny_home_passphrase") || ""
        if (!Global.contains("ojuny_home_mode"))
            Global.insert("ojuny_home_mode", mode)
        updateSelection()
    }
}
