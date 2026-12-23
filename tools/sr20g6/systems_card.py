"""Live 1.18 drill after parked.py. Only use in a disposable test package."""
import argparse
from pathlib import Path
import time
import json
import trial as t
import lifecycle
import capture
from release import VERSION

def run(api, args, log):
    api.refresh_catalogs()
    lifecycle.verify_aircraft(api, lifecycle.field_path(args.acf, args.version))
    field=t.MOD
    fuel='laminar/sr22/fuel_sel_'
    pfd="sim/GPS/g1000n1_popup"
    refs=dict(running=t.REFS["running"], speed=t.POS+'groundspeed', contact="sim/flightmodel2/gear/on_ground",
              seconds=t.REFS['time'],battery="sim/cockpit2/electrical/battery_on",
              bus="sim/cockpit2/electrical/bus_volts",avionics="sim/cockpit2/switches/avionics_power_on",
              selector="laminar/sr22/fuel_selector_pos",tank="sim/cockpit2/fuel/fuel_tank_selector",
              backup="sim/cockpit2/EFIS/G1000_reversionary_mode",gear="sim/flightmodel2/gear/is_chocked",
              static="sim/cockpit2/switches/alternate_static_air_ratio",air="laminar/sr22/alt_air_pull",
              caps="sr20g6/caps/pin_installed", deployed="sr20g6/caps/deployed",
              failure="sim/operation/failures/rel_g_fuel", water="sim/operation/failures/rel_fuel_water",
              cover="sr20g6/caps/cover_removed",lights="laminar/sr22/annunciators/flaps_up",
              startup="sim/cockpit/g1000/g1000_n1_overlay",
              init="sim/cockpit2/fuel/fuel_totalizer_init_kg",
              used="sim/cockpit2/fuel/fuel_totalizer_sum_kg",
              database="sim/cockpit/g1000/g1000_n2_overlay",fuel_stage=field+"eis_fuel_stage")
    if args.version>=139:
        refs.update(proposed=field+"eis_fuel_initial_gal", added=field+"eis_fuel_added_gal")
    if field+"eis_startup_stage" in api.datarefs: refs["phase"]=field+"eis_startup_stage"
    for n in ("version active fuel_guard_open eis_pfd_draws electrics_ready cb_fuel_qty_open cb_fuel_qty_blocked "
              "backup_actual parked sample_count water_samples gascolator_seconds dipstick_out inspected "
              "bat1_wh bat2_wh fuel_delta_gal").split():
        refs[n]=field+("backup" if n=="backup_actual" else n)
    api.require_datarefs(refs.values())
    def sample(label,shot=False):
        raw=api.get_batch(refs.values())
        s={k:raw[r][:3] if isinstance(raw[r],list) else raw[r] for k,r in refs.items()}
        log['observations'].append(dict(label=label,**s))
        if s['version']!=args.version or s['speed']>.25 or s['contact']!=[1,1,1] or s['running'][0] or s['deployed']:
            raise RuntimeError('Invalid parked aircraft')
        if shot: capture.screenshot(api,args.xplane/'Output/screenshots',args.out,label,log,paused=False)
        return s
    def send(name,delay=.45):
        api.command(name,.2)
        time.sleep(delay)
    def view(label,cmd):
        send(cmd,.9)
        try: return sample(label,True)
        finally: send(cmd)
    def check(label,**kv):
        s=sample(label)
        bad={k:s[k] for k,v in kv.items() if s[k]!=v}
        if bad: log['errors'].append([label,bad])
        return s
    if api.get_scalar(t.PAUSED)!=1: raise RuntimeError("Requires paused flight")
    initial=sample('initial')
    if initial.get('phase',0) in (3,4):
        raise RuntimeError("Fuel prompt requires a fresh cold flight. Run this card before powering the avionics.")
    if any(initial[k] for k in ('selector','tank','avionics','failure','air','static','water','cover')) or any(initial['battery'][:2]):
        raise RuntimeError('Expected cold aircraft')
    try:
        t.pause(api,False,10)
        time.sleep(1)
        check('ready',active=1,caps=1)
        for side,idx,feed in [('left',1,1),('right',2,3)]:
            send(fuel+side+'_select')
            send(fuel+side)
            check(side+'_blocked',selector=idx,tank=feed)
            send(fuel+side+'_off')
            check(side+'_direct_blocked',selector=idx,tank=feed)
            send(field+'fuel_release')
            check(side+'_released',fuel_guard_open=1)
            send(fuel+side)
            check(side+'_off',selector=0 if idx==1 else 3,tank=0,fuel_guard_open=0)
        send('sim/altair/alternate_air_on_1')
        check('air_on',air=1,static=0)
        send('sim/altair/alternate_air_off_1')
        send('sim/ice/alternate_static_port')
        check('static_on',static=1,air=0)
        if api.get_scalar(refs['static']): send('sim/ice/alternate_static_port')
        check('normal_air',static=0,air=0)
        # The exterior check_* aliases select and show Walkaround. Calling
        # view() here would hide it before the screenshot.
        before=sample('inspection_ready')
        if not before['parked'] or before['dipstick_out']:
            raise RuntimeError('Expected parked aircraft with dipstick seated')
        send(field+'check_dipstick')
        if not api.get_scalar(refs['dipstick_out']):
            raise RuntimeError('Dipstick inspection did not open')
        try:
            check('check_dipstick',dipstick_out=1)
            send(field+'check_inspect')
            check('check_inspect',inspected=1)
            for count,item in enumerate(('left','left_collector','right','right_collector'),1):
                send(field+'check_'+item,.35)
                # A repeated sample replaces that cup. Only a fresh set
                # increments the counter on every successive drain.
                expected={} if before['sample_count'] else {'sample_count':count}
                check('check_'+item,water_samples=0,**expected)
            send(field+'check_gascolator',.35)
            sample('check_gascolator')
            deadline=time.monotonic()+15
            while api.get_scalar(refs['gascolator_seconds'])>0 and time.monotonic()<deadline:
                time.sleep(.2)
            check('samples',sample_count=5,water_samples=0,gascolator_seconds=0,dipstick_out=1,inspected=1)
            sample('walkaround',True)
        finally:
            send(field+'walkaround')
        send(field+'dipstick')  # hardware binding reseats without reopening
        check('dipstick_seated',dipstick_out=0)
        send("sim/electrical/battery_2_on",.9)
        check("bat2",lights=0,electrics_ready=1,backup_actual=2)
        send("sim/electrical/battery_1_on",.7)
        send(field+"cb_fuel_qty")
        check('qty_failed',failure=6,cb_fuel_qty_open=1,fuel_delta_gal=-1)
        view('breakers',field+"electrical")
        send(field+"cb_fuel_qty")
        check("qty_recovered",failure=0,cb_fuel_qty_open=0)
        view('engine_log',field+'start_log')
        view('afcs',field+'guidance')
        s=view("cold_pfd",pfd)
        if s['eis_pfd_draws']<=initial['eis_pfd_draws'] or s['backup'][0]!=1:
            log['errors'].append('PFD unavailable')
        send('sim/systems/avionics_on')
        deadline=time.monotonic()+35
        while api.get_scalar(refs['database'])!=-1 and time.monotonic()<deadline:
            time.sleep(.3)
        check("mfd_database",avionics=1,database=-1,fuel_stage=0)
        send("sim/GPS/g1000n3_ent",1.2)
        s=view("initial_fuel",capture.MFD)
        if s["fuel_stage"]!=1:
            log["errors"].append("Missing fuel initialization prompt")
        else:
            send('sim/GPS/g1000n3_softkey3')
            if args.version>=139:
                check("fuel_tabs",fuel_stage=1,proposed=26,init=s["init"],used=s["used"])
            send('sim/GPS/g1000n3_softkey10')
            if args.version>=139:
                check("fuel_undo",fuel_stage=1,proposed=s["proposed"],added=0,
                      init=s["init"],used=s["used"])
                send('sim/GPS/g1000n3_clr')
            check("fuel_cancelled",fuel_stage=0,init=s["init"],used=s["used"])
    finally:
        try:
            send('sim/systems/avionics_off')
            send(field+'cb_reset')
            if api.get_scalar(refs['air']): send('sim/altair/alternate_air_off_1')
            if api.get_scalar(refs['static']): send('sim/ice/alternate_static_port')
            if api.get_scalar(refs['dipstick_out']): send(field+'dipstick')
            send(field+'fuel_release')
            send(fuel+'left_off')
            for n in (1,2): send(f'sim/electrical/battery_{n}_off')
            s=check("restored",failure=0,selector=0,tank=0,static=0,air=0,dipstick_out=0,fuel_guard_open=0)
            if s['battery']!=initial['battery']: raise RuntimeError("battery restoration")
        finally: t.pause(api,True,10)
    if log['errors']: raise RuntimeError(log['errors'])
    log['status']='pass'

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--port',type=int,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--xplane',type=Path,default=Path("D:/X-Plane 12"))
    p.add_argument('--acf',default=t.PATH)
    p.add_argument('--version',type=int,default=VERSION)
    args=p.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    log=dict(observations=[],captures={},errors=[],status='incomplete')
    try:
        with t.XPlaneApi(args.port,timeout=45,workers=12) as api: run(api,args,log)
    finally:
        (args.out/'results.json').write_text(json.dumps(log,indent=2))
        print(log['status'],args.out)
