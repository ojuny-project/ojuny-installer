import io.calamares.core

import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Rectangle {
    width: parent.width
    height: parent.height
    color: "#2d353b"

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
            text: qsTr("Choose the template. The bundled template is set up for this machine. Paste a repository link to use a custom template: the installer clones it and adds your user, hostname and hardware.")
        }

        ButtonGroup {
            id: modeGroup
        }

        RadioButton {
            id: bundledButton
            text: qsTr("Use the bundled Ojuny template")
            spacing: 8
            palette.windowText: "#d3c6aa"
            palette.highlight: "#a7c080"
            palette.highlightedText: "#2d353b"
            ButtonGroup.group: modeGroup
            indicator: Rectangle {
                implicitWidth: 18
                implicitHeight: 18
                x: bundledButton.leftPadding
                y: parent.height / 2 - height / 2
                radius: 9
                color: "#343f44"
                border.width: 1
                border.color: bundledButton.checked ? "#a7c080" : "#475258"
                Rectangle {
                    width: 10
                    height: 10
                    radius: 5
                    anchors.centerIn: parent
                    color: "#a7c080"
                    visible: bundledButton.checked
                }
            }
            onCheckedChanged: if (checked) Global.insert("ojuny_template_mode", "bundled")
        }

        RadioButton {
            id: customButton
            text: qsTr("Use a custom template repository")
            spacing: 8
            palette.windowText: "#d3c6aa"
            palette.highlight: "#a7c080"
            palette.highlightedText: "#2d353b"
            ButtonGroup.group: modeGroup
            indicator: Rectangle {
                implicitWidth: 18
                implicitHeight: 18
                x: customButton.leftPadding
                y: parent.height / 2 - height / 2
                radius: 9
                color: "#343f44"
                border.width: 1
                border.color: customButton.checked ? "#a7c080" : "#475258"
                Rectangle {
                    width: 10
                    height: 10
                    radius: 5
                    anchors.centerIn: parent
                    color: "#a7c080"
                    visible: customButton.checked
                }
            }
            onCheckedChanged: if (checked) Global.insert("ojuny_template_mode", "custom")
        }

        GridLayout {
            Layout.fillWidth: true
            columns: 2
            visible: customButton.checked

            Label {
                text: qsTr("Repository URL")
                color: "#d3c6aa"
            }

            TextField {
                id: urlField
                Layout.fillWidth: true
                color: "#d3c6aa"
                placeholderTextColor: "#7a8478"
                placeholderText: "https://github.com/you/ojuny-template"
                background: Rectangle {
                    color: "#343f44"
                    border.color: "#475258"
                    radius: 3
                }
                onTextChanged: Global.insert("ojuny_template_url", text)
            }

            Label {
                text: qsTr("Git token")
                color: "#d3c6aa"
            }

            TextField {
                id: tokenField
                Layout.fillWidth: true
                color: "#d3c6aa"
                placeholderTextColor: "#7a8478"
                echoMode: TextInput.Password
                placeholderText: qsTr("Optional, HTTPS only")
                background: Rectangle {
                    color: "#343f44"
                    border.color: "#475258"
                    radius: 3
                }
                onTextChanged: Global.insert("ojuny_template_token", text)
            }

            Label {
                text: qsTr("Branch")
                color: "#d3c6aa"
            }

            TextField {
                id: branchField
                Layout.fillWidth: true
                color: "#d3c6aa"
                placeholderTextColor: "#7a8478"
                placeholderText: qsTr("Optional, defaults to the repository default")
                background: Rectangle {
                    color: "#343f44"
                    border.color: "#475258"
                    radius: 3
                }
                onTextChanged: Global.insert("ojuny_template_branch", text)
            }
        }

        Text {
            Layout.fillWidth: true
            visible: customButton.checked
            color: "#d3c6aa"
            wrapMode: Text.WordWrap
            text: qsTr("In custom mode Ojuny clones the repository, keeps its configuration, and writes your user, hostname, hardware and nixosConfigurations entry. An HTTPS URL with a token writes ~/.git-credentials with mode 0600; an SSH clone uses your key and gets no credential helper.")
        }
    }

    Component.onCompleted: {
        var savedMode = Global.value("ojuny_template_mode") || "bundled";
        var savedUrl = Global.value("ojuny_template_url") || "";
        var savedToken = Global.value("ojuny_template_token") || "";
        var savedBranch = Global.value("ojuny_template_branch") || "";

        if (!Global.contains("ojuny_template_mode"))
            Global.insert("ojuny_template_mode", savedMode);
        if (!Global.contains("ojuny_template_url"))
            Global.insert("ojuny_template_url", savedUrl);
        if (!Global.contains("ojuny_template_token"))
            Global.insert("ojuny_template_token", savedToken);
        if (!Global.contains("ojuny_template_branch"))
            Global.insert("ojuny_template_branch", savedBranch);

        customButton.checked = savedMode === "custom";
        bundledButton.checked = savedMode !== "custom";
        urlField.text = savedUrl;
        tokenField.text = savedToken;
        branchField.text = savedBranch;
    }
}
