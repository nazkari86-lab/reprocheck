use reprocheck_rank::{
    enroll, enroll_pair, issue, model::Mode, sha, verify, verify_pair, Result, Statement,
};
use std::fs::{File, OpenOptions};
use std::io::{Read, Write};

fn read(path: &str) -> Result<Vec<u8>> {
    let mut v = Vec::new();
    File::open(path)
        .map_err(|_| "cannot open input")?
        .take(512001)
        .read_to_end(&mut v)
        .map_err(|_| "read failed")?;
    if v.len() > 512000 {
        return Err("oversize input");
    }
    Ok(v)
}

fn write(path: &str, b: &[u8]) -> Result<()> {
    let mut opts = OpenOptions::new();
    opts.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        opts.mode(0o600);
    }
    opts.open(path)
        .map_err(|_| "output must be a new file")?
        .write_all(b)
        .map_err(|_| "write failed")
}

fn top(raw: &str) -> Result<usize> {
    raw.parse().map_err(|_| "cutoff")
}

fn run(args: &[String]) -> Result<()> {
    match args{
        [cmd,p,y,slot,a,s] if cmd=="gap-enroll" => {
            let (anchor,secret)=reprocheck_rank::gap::enroll(&read(p)?,&read(y)?,slot)?;
            write(s,&secret)?;
            write(a,&anchor)?;
            println!("{}",sha(&anchor));
        },
        [cmd,p,a,pin,s,f] if cmd=="gap-issue" => {
            let result=reprocheck_rank::gap::issue(&read(p)?,&read(a)?,pin,&read(s)?)?;
            write(f,&result)?;
        },
        [cmd,p,a,pin,f] if cmd=="gap-verify" => {
            let result=reprocheck_rank::gap::verify(&read(p)?,&read(a)?,pin,&read(f)?)?;
            println!("{}",serde_json::to_string(&result).map_err(|_|"output")?);
        },
        [cmd,p,q,r,a,s,b,t] if cmd=="enroll-pair" => {
            let ((left,x),(right,y))=enroll_pair(&read(p)?,&read(q)?,&read(r)?)?;
            write(s,&x)?;
            write(t,&y)?;
            write(a,&left)?;
            write(b,&right)?;
            println!("{} {}",sha(&left),sha(&right));
        },
        [cmd,p,a,x,k,f,q,b,y,l,g] if cmd=="verify-pair" => {
            let pair=verify_pair(
                Statement{panel:&read(p)?,anchor:&read(a)?,pin:x,top:top(k)?,report:&read(f)?},
                Statement{panel:&read(q)?,anchor:&read(b)?,pin:y,top:top(l)?,report:&read(g)?}
            )?;
            println!("{}",serde_json::to_string(&pair).map_err(|_|"output")?);
        },
        [cmd,p,r,a,s] if cmd=="enroll" => {
            let (anchor,secret)=enroll(&read(p)?,&read(r)?)?;
            write(s,&secret)?;
            write(a,&anchor)?;
            println!("{}",sha(&anchor));
        },
        [cmd,p,a,s,k,m,f] if cmd=="issue" => {
            let mode=match m.as_str() {"pruned"=>Mode::Pruned,"direct"=>Mode::Direct,_=>return Err("mode")};
            let ticket=issue(&read(p)?,&read(a)?,&read(s)?,top(k)?,mode)?;
            write(f,&ticket)?;
        },
        [cmd,p,a,pin,k,f] if cmd=="verify" => {
            let r=verify(&read(p)?,&read(a)?,pin,top(k)?,&read(f)?)?;
            println!("{}",serde_json::to_string(&r).map_err(|_|"output")?);
        },
        _=>return Err("use enroll PANEL REFERENCE ANCHOR PRIVATE | enroll-pair A B REF ANCHOR_A PRIVATE_A ANCHOR_B PRIVATE_B | issue PANEL ANCHOR PRIVATE K pruned|direct REPORT | verify PANEL ANCHOR SHA256 K REPORT | verify-pair <two verify argument lists>"),
    }
    Ok(())
}
fn main() {
    if let Err(e) = run(&std::env::args().skip(1).collect::<Vec<_>>()) {
        eprintln!("REJECT {e}");
        std::process::exit(1);
    }
}
