<?php

require_once "loxberry_system.php";
require_once "loxberry_web.php";
require_once "loxberry_log.php";

$version = LBSystem::pluginversion();
$form = isset($_REQUEST['form']) ? $_REQUEST['form'] : 'main';
$L = LBSystem::readlanguage("language.ini");
$plugincfg = json_decode(file_get_contents("$lbpconfigdir/pluginconfig.json"), true);
$navbar = array();

if (isset($_GET['action']) && $_GET['action'] === 'publish') {
    header('Content-Type: application/json');

    // LoxBerry installs the plugin "bin/" folder into $lbpbindir
    // (/opt/loxberry/bin/plugins/<folder>), separate from the webfrontend files.
    global $lbpbindir, $lbpconfigdir, $lbsconfigdir;

    $fetch_script = $lbpbindir . '/fetch_waste.py';
    $publish_script = $lbpbindir . '/publish_mqtt.py';
    $status_path = $lbpconfigdir . '/status.json';
    $fetch_err = $lbpconfigdir . '/fetch.err';
    $publish_err = $lbpconfigdir . '/publish.err';

    // The web (PHP) context does not inherit LoxBerry's cron env vars, so pass
    // the plugin config dir (address config) and system config dir (MQTT broker
    // credentials in general.json) explicitly to the Python scripts.
    $env_prefix = 'LBPCONFIG=' . escapeshellarg($lbpconfigdir)
        . ' LBSCONFIG=' . escapeshellarg($lbsconfigdir) . ' ';

    // Keep stderr OUT of status.json: only clean JSON (stdout) goes to the file,
    // otherwise warnings would corrupt the JSON the publish step parses.
    $fetch_cmd = $env_prefix . 'python3 "' . $fetch_script . '" > "' . $status_path . '" 2> "' . $fetch_err . '"';
    $publish_cmd = $env_prefix . 'python3 "' . $publish_script . '" "' . $status_path . '" 2> "' . $publish_err . '"';

    exec($fetch_cmd, $fetch_output, $fetch_code);
    exec($publish_cmd, $publish_output, $publish_code);

    // Merge captured stderr into the reported output for diagnostics.
    $fetch_stderr = @file_get_contents($fetch_err);
    $publish_stderr = @file_get_contents($publish_err);
    if ($fetch_stderr !== false && $fetch_stderr !== '') {
        $fetch_output[] = trim($fetch_stderr);
    }
    if ($publish_stderr !== false && $publish_stderr !== '') {
        $publish_output[] = trim($publish_stderr);
    }

    echo json_encode([
        'status' => ($fetch_code === 0 && $publish_code === 0) ? 'ok' : 'error',
        'fetch_code' => $fetch_code,
        'publish_code' => $publish_code,
        'fetch_output' => implode("\n", $fetch_output),
        'publish_output' => implode("\n", $publish_output),
        'fetch_script' => $fetch_script,
        'publish_script' => $publish_script,
        'status_path' => $status_path,
    ], JSON_UNESCAPED_SLASHES);
    exit;
}

// Navigation tabs (Settings / Log files), the standard LoxBerry plugin layout.
// The navbar must be defined before lbheader() renders it. Use literal labels so
// the tabs are never blank even if the language file is missing a key.
$navbar[1]['Name'] = 'Settings';
$navbar[1]['URL'] = 'index.php?form=main';
$navbar[2]['Name'] = 'Log files';
$navbar[2]['URL'] = 'index.php?form=logs';
if ($form === 'logs') {
    $navbar[2]['active'] = true;
} else {
    $navbar[1]['active'] = true;
}

LBWeb::lbheader($L['BASIC.LABEL_PLUGINTITLE'] . " V$version", "https://wiki.loxberry.de", "help.html", true);

if ($form === 'main') {
    form_main();
} elseif ($form === 'logs') {
    form_logs();
} else {
    form_main();
}

LBWeb::lbfooter();
exit;

function form_main()
{
    global $L, $lbptemplatedir, $lbpconfigdir;
    $ajaxcfgfile = "LBPCONFIG/" . basename($lbpconfigdir) . "/pluginconfig.json";
    include "$lbptemplatedir/index_php.html";
}

function form_logs()
{
    global $lbplogdir, $lbpconfigdir;

    // This plugin writes plain log/error files (it does not register logs in
    // LoxBerry's log database), so show those files directly. Each entry is a
    // [label => absolute path] pair.
    $files = array(
        'cron.log'    => rtrim($lbplogdir, '/') . '/cron.log',
        'fetch.err'   => rtrim($lbpconfigdir, '/') . '/fetch.err',
        'publish.err' => rtrim($lbpconfigdir, '/') . '/publish.err',
    );

    echo '<div data-role="content" style="padding:1em;">';

    $shown = false;
    foreach ($files as $label => $path) {
        if (!is_file($path)) {
            continue;
        }
        $contents = @file_get_contents($path);
        if ($contents === false) {
            continue;
        }
        if (trim($contents) === '') {
            $contents = '(empty)';
        }
        $shown = true;
        echo '<h3 style="margin-top:1em;">' . htmlspecialchars($label) . '</h3>';
        echo '<pre style="white-space:pre-wrap;word-break:break-word;background:#1e1e1e;'
            . 'color:#e0e0e0;padding:1em;border-radius:6px;max-height:400px;overflow:auto;">';
        echo htmlspecialchars($contents);
        echo '</pre>';
    }

    if (!$shown) {
        echo '<p>No log files found yet. They appear after the first daily run or '
            . 'a manual refresh (Save / Test on the Settings tab).</p>';
    }

    echo '</div>';
}
