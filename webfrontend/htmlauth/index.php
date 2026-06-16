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
// The navbar must be defined before lbheader() renders it.
$navbar[1]['Name'] = $L['BASIC.LABEL_SETTINGS'];
$navbar[1]['URL'] = 'index.php?form=main';
$navbar[2]['Name'] = $L['BASIC.LABEL_LOGFILES'];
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
    global $L, $lbplogdir;

    // Prefer LoxBerry's log database listing (if any logs were registered),
    // otherwise fall back to showing the raw cron.log this plugin writes.
    $loglist = LBWeb::loglist_html();
    $cronlog = rtrim($lbplogdir, '/') . '/cron.log';

    echo '<div data-role="content">';

    if (is_string($loglist) && trim(strip_tags($loglist)) !== '') {
        echo $loglist;
    }

    if (is_file($cronlog)) {
        $contents = @file_get_contents($cronlog);
        echo '<h3>cron.log</h3>';
        echo '<pre style="white-space:pre-wrap;word-break:break-word;background:#1e1e1e;color:#e0e0e0;padding:1em;border-radius:6px;max-height:500px;overflow:auto;">';
        echo htmlspecialchars($contents !== false ? $contents : '');
        echo '</pre>';
    } elseif (!is_string($loglist) || trim(strip_tags($loglist)) === '') {
        echo '<p>' . htmlspecialchars($L['BASIC.LABEL_NOLOGS']) . '</p>';
    }

    echo '</div>';
}
